from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import secrets
import time
import uuid
from collections.abc import Iterable
from types import TracebackType
from typing import Any, Literal, Self
from urllib.parse import urlparse

import aiohttp

from .const import (
    API_ENDPOINT_ACCESS_TOKEN,
    API_ENDPOINT_GET_MESSAGE_CALLBACK,
    API_ENDPOINT_GET_PLAY_TOKEN_KEY,
    API_ENDPOINT_SET_MESSAGE_CALLBACK,
    API_V2_DEVICE_PROPERTY_GET,
    ERROR_CODE_INVALID_APP,
    ERROR_CODE_INVALID_SIGN,
    ERROR_CODE_SUCCESS,
    ERROR_CODE_TOKEN_OVERDUE,
    PARAM_ACCESS_TOKEN,
    PARAM_APP_ID,
    PARAM_CODE,
    PARAM_CURRENT_DOMAIN,
    PARAM_DATA,
    PARAM_DEVICE_ID,
    PARAM_ID,
    PARAM_MSG,
    PARAM_NONCE,
    PARAM_PARAMS,
    PARAM_RESULT,
    PARAM_SIGN,
    PARAM_SYSTEM,
    PARAM_TIME,
    PARAM_TOKEN,
    PARAM_VER,
)
from .exceptions import (
    ConnectFailedException,
    ImouException,
    InvalidAppIdOrSecretException,
    RequestFailedException,
)

_LOGGER: logging.Logger = logging.getLogger(__package__)

CONNECTION_LIMIT = 10
DOWNLOAD_MAX_BYTES = 8 * 1024 * 1024
# Open Platform traffic dashboards key off this; set on every request so a
# Home Assistant shared session (which we do not own) still reports correctly.
CLIENT_TYPE_HEADER = {"Client-Type": "HomeAssistant"}

REDACTED = "***"
_SECRET_RESPONSE_FIELDS = frozenset(
    {
        PARAM_ACCESS_TOKEN,
        "playToken",
        "playTokenV2",
        "playTokenKey",
        "playTokenKeyV2",
    }
)


def _redacted_request(body: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of a request body with its credentials masked.

    ``sign`` is an MD5 over the app secret together with the ``time`` and
    ``nonce`` printed beside it, so logging it in full is enough for a reader of
    the log to attack the secret offline. The app id is left alone: it names the
    account but cannot authenticate on its own.
    """
    system = {**body[PARAM_SYSTEM], PARAM_SIGN: REDACTED}
    params = body[PARAM_PARAMS]
    if PARAM_TOKEN in params:
        params = {**params, PARAM_TOKEN: REDACTED}
    # bindDevice sends the device password in params.code.
    if "code" in params:
        params = {**params, "code": REDACTED}
    return {**body, PARAM_SYSTEM: system, PARAM_PARAMS: params}


def _redacted_value(value: Any) -> Any:
    """Mask play tokens, play-token keys, and access tokens in a logged value."""
    if isinstance(value, dict):
        return {
            key: REDACTED
            if key in _SECRET_RESPONSE_FIELDS and isinstance(item, str) and item
            else _redacted_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redacted_value(item) for item in value]
    return value


def _redacted_response(body: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of a response body with secrets masked."""
    return _redacted_value(body)


def _exception_reason(exception: BaseException) -> str:
    """Name a transport failure. TimeoutError has an empty ``str()``."""
    text = str(exception).strip()
    name = type(exception).__name__
    if text:
        return f"{name}: {text}"
    return name


def _download_log_host(url: str) -> str:
    """Host only: snapshot URLs can carry signed paths."""
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if not host:
        return REDACTED
    if parsed.port:
        return f"{host}:{parsed.port}"
    return host


class ImouOpenApiClient:
    """Async client for Imou Open Platform HTTP API."""

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        api_url: str,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self._app_id = app_id
        self._app_secret = app_secret
        self._api_url = api_url
        self._access_token: str | None = None
        self._session = session
        self._owns_session = session is None
        self._session_lock = asyncio.Lock()
        self._token_lock = asyncio.Lock()

    async def _async_get_session(self) -> aiohttp.ClientSession:
        async with self._session_lock:
            if self._session is not None and not self._session.closed:
                return self._session
            if not self._owns_session:
                raise ConnectFailedException("http session is closed")
            self._session = aiohttp.ClientSession(
                headers=CLIENT_TYPE_HEADER,
                # Requests are issued in batches per poll; cap them so a large
                # account cannot open a connection per device at once. The cap
                # is per host, not total: snapshots come from storage rather
                # than the API host, and a handful of slow downloads holding
                # every slot in one shared pool would queue API calls until
                # they hit their own deadline and report a connection failure.
                connector=aiohttp.TCPConnector(limit_per_host=CONNECTION_LIMIT),
            )
            return self._session

    async def async_download(self, url: str, timeout: int = 120) -> bytes:  # noqa: ASYNC109
        """GET a binary payload such as a device snapshot.

        The timeout is handed to aiohttp rather than wrapped in asyncio.timeout so
        it covers connecting and reading as one budget, which is what a caller
        downloading a snapshot over a slow link actually wants to bound.
        """
        session = await self._async_get_session()
        try:
            # Released via the context manager: an error status returns early, and
            # the pool is capped, so a held connection would stall later calls.
            async with session.get(
                url,
                headers=CLIENT_TYPE_HEADER,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as response:
                if response.status != 200:
                    _LOGGER.warning(
                        "download failed host=%s status=%s",
                        _download_log_host(url),
                        response.status,
                    )
                    raise RequestFailedException(
                        f"request failed,status code {response.status}",
                        status_code=response.status,
                    )
                headers = getattr(response, "headers", None)
                content_length = (
                    headers.get("Content-Length") if headers is not None else None
                )
                if content_length is not None:
                    try:
                        if int(content_length) > DOWNLOAD_MAX_BYTES:
                            raise RequestFailedException("download exceeded size limit")
                    except (TypeError, ValueError):
                        pass
                reader = getattr(response, "content", None)
                if reader is not None and hasattr(reader, "readany"):
                    # StreamReader.read(n) returns only the bytes already
                    # buffered, not the rest of the body. One call leaves a
                    # snapshot JPEG cut off, and the picture shows the top only.
                    chunks: list[bytes] = []
                    total = 0
                    while True:
                        block = await reader.readany()
                        if not block:
                            break
                        total += len(block)
                        if total > DOWNLOAD_MAX_BYTES:
                            raise RequestFailedException("download exceeded size limit")
                        chunks.append(block)
                    return b"".join(chunks)
                body = await response.read()
                if len(body) > DOWNLOAD_MAX_BYTES:
                    raise RequestFailedException("download exceeded size limit")
                return body
        except ImouException:
            raise
        except Exception as exception:
            # Reaching storage is its own network hop; report it the way a failed
            # API call is reported so callers have one family to catch.
            reason = _exception_reason(exception)
            _LOGGER.warning(
                "download failed host=%s reason=%s",
                _download_log_host(url),
                reason,
            )
            raise ConnectFailedException(f"connect failed,{reason}") from exception

    async def async_close(self) -> None:
        """Close the HTTP session this client created.

        A session passed in by the caller, such as Home Assistant's shared
        client, is left open.
        """
        async with self._session_lock:
            if not self._owns_session:
                return
            session = self._session
            self._session = None
            if session is not None and not session.closed:
                await session.close()

    async def __aenter__(self) -> Self:
        """Enter the async context manager."""
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Close any owned HTTP session on context exit."""
        await self.async_close()

    @property
    def app_id(self) -> str:
        """Open Platform application id used to sign requests."""
        return self._app_id

    async def async_get_token(self) -> None:
        """Fetch and store accessToken."""
        async with self._token_lock:
            await self._async_fetch_token()

    def _has_usable_token(self, stale_token: str | None) -> bool:
        """Return True when a token is held and it is not the rejected one."""
        return self._access_token is not None and self._access_token != stale_token

    async def _async_ensure_token(self, stale_token: str | None = None) -> None:
        """Fetch an accessToken unless a usable one is already held.

        Concurrent callers coalesce into a single request: every waiter re-checks
        after acquiring the lock and returns early once someone else has
        refreshed. ``stale_token`` is the token the caller saw rejected, so a
        refresh only happens while that same token is still the current one.
        """
        if self._has_usable_token(stale_token):
            return
        async with self._token_lock:
            if self._has_usable_token(stale_token):
                return
            await self._async_fetch_token()

    async def _async_fetch_token(self) -> None:
        """Request accessToken and apply any regional host redirect."""
        response = await self._async_request_api(
            API_ENDPOINT_ACCESS_TOKEN, {}, refresh_on_expiry=False
        )
        token = response.get(PARAM_ACCESS_TOKEN) if isinstance(response, dict) else None
        if not isinstance(token, str) or not token.strip():
            raise RequestFailedException(
                "accessToken missing or invalid in token response"
            )
        new_api_url: str | None = None
        if PARAM_CURRENT_DOMAIN in response:
            raw = response[PARAM_CURRENT_DOMAIN]
            if isinstance(raw, str) and raw.strip():
                domain = raw.strip()
                if "://" not in domain:
                    domain = f"https://{domain}"
                parsed = urlparse(domain)
                if parsed.netloc:
                    new_api_url = parsed.netloc
        self._access_token = token
        if new_api_url is not None:
            self._api_url = new_api_url

    async def async_request_api(
        self, endpoint: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """POST to an API endpoint; returns the result data object."""
        return await self._async_request_api(endpoint, params, refresh_on_expiry=True)

    async def _async_request_api(
        self,
        endpoint: str,
        params: dict[str, Any] | None,
        *,
        refresh_on_expiry: bool,
    ) -> dict[str, Any]:
        payload = dict(params) if params else {}
        if endpoint != API_ENDPOINT_ACCESS_TOKEN:
            await self._async_ensure_token()
            payload[PARAM_TOKEN] = self._access_token
        token_used = payload.get(PARAM_TOKEN)
        timestamp = int(time.time())
        nonce = secrets.token_urlsafe()
        sign = hashlib.md5(
            f"time:{timestamp},nonce:{nonce},appSecret:{self._app_secret}".encode()
        ).hexdigest()
        request_id = str(uuid.uuid4())
        headers = {**CLIENT_TYPE_HEADER, "Content-Type": "application/json"}
        body = {
            PARAM_SYSTEM: {
                PARAM_VER: "1.0",
                PARAM_SIGN: sign,
                PARAM_APP_ID: self._app_id,
                PARAM_TIME: timestamp,
                PARAM_NONCE: nonce,
            },
            PARAM_PARAMS: payload,
            PARAM_ID: request_id,
        }
        url = f"https://{self._api_url}{endpoint}"
        session = await self._async_get_session()
        try:
            async with asyncio.timeout(30):
                # Released by the context manager: the pool is capped, so a body
                # that dies mid-read must not strand its connection and starve
                # every poll that follows.
                async with session.request(
                    "POST", url, json=body, headers=headers
                ) as response:
                    status = response.status
                    text = await response.text()
        except Exception as exception:
            reason = _exception_reason(exception)
            _LOGGER.warning(
                "OpenAPI request failed endpoint=%s reason=%s",
                endpoint,
                reason,
            )
            raise ConnectFailedException(f"connect failed,{reason}") from exception
        # A 5xx is the far side being unable to serve, which reads to a user as
        # not getting through; a 4xx is this request being refused. Parsing the
        # body first used to report either as a connection failure, because an
        # error page is not JSON.
        if status >= 500:
            _LOGGER.warning(
                "OpenAPI request failed endpoint=%s status=%s",
                endpoint,
                status,
            )
            raise ConnectFailedException(
                f"connect failed,status code {status}", status_code=status
            )
        if status != 200:
            _LOGGER.warning(
                "OpenAPI request refused endpoint=%s status=%s",
                endpoint,
                status,
            )
            raise RequestFailedException(
                f"request failed,status code {status}", status_code=status
            )
        try:
            response_body = json.loads(text)
        except ValueError as exception:
            raise RequestFailedException(
                f"malformed response,{exception}", status_code=status
            ) from exception
        if _LOGGER.isEnabledFor(logging.DEBUG):
            _LOGGER.debug(
                "url: %s request body: %s response: %s",
                url,
                _redacted_request(body),
                _redacted_response(response_body),
            )
        result = (
            response_body.get(PARAM_RESULT) if isinstance(response_body, dict) else None
        )
        if not isinstance(result, dict) or PARAM_CODE not in result:
            raise RequestFailedException(
                "malformed response,missing result", status_code=status
            )
        result_code = str(result[PARAM_CODE])
        result_message = result.get(PARAM_MSG) or ""
        if result_code != ERROR_CODE_SUCCESS:
            msg = result_code + ":" + result_message
            if result_code in (ERROR_CODE_INVALID_SIGN, ERROR_CODE_INVALID_APP):
                _LOGGER.warning(
                    "OpenAPI auth failed endpoint=%s code=%s",
                    endpoint,
                    result_code,
                )
                raise InvalidAppIdOrSecretException(
                    msg, status_code=status, api_code=result_code
                )
            if result_code == ERROR_CODE_TOKEN_OVERDUE and refresh_on_expiry:
                _LOGGER.debug(
                    "OpenAPI token expired endpoint=%s; refreshing",
                    endpoint,
                )
                await self._async_ensure_token(stale_token=token_used)
                return await self._async_request_api(
                    endpoint, params, refresh_on_expiry=False
                )
            if endpoint == API_V2_DEVICE_PROPERTY_GET and result_code in (
                "DV1026",
                "DV1049",
            ):
                _LOGGER.debug(
                    "OpenAPI property.get probe returned endpoint=%s code=%s msg=%s",
                    endpoint,
                    result_code,
                    result_message,
                )
            else:
                _LOGGER.warning(
                    "OpenAPI request failed endpoint=%s code=%s msg=%s",
                    endpoint,
                    result_code,
                    result_message,
                )
            raise RequestFailedException(msg, status_code=status, api_code=result_code)
        response_data = result.get(PARAM_DATA, {})
        if response_data is None:
            response_data = {}
        return response_data

    async def async_set_message_callback(
        self,
        *,
        status: Literal["on", "off"],
        callback_url: str | None = None,
        callback_flag: str | Iterable[str] | None = None,
        base_push: str = "2",
    ) -> dict[str, Any]:
        """Register or unregister Imou Open Platform message callback."""
        params: dict[str, Any] = {
            "status": status,
            "basePush": base_push,
        }
        if status == "on":
            if callback_url is None:
                raise ValueError("callback_url is required when status is 'on'")
            params["callbackUrl"] = callback_url
            if callback_flag is None:
                params["callbackFlag"] = "alarm,deviceStatus"
            elif isinstance(callback_flag, str):
                params["callbackFlag"] = callback_flag
            else:
                params["callbackFlag"] = ",".join(callback_flag)
        return await self.async_request_api(API_ENDPOINT_SET_MESSAGE_CALLBACK, params)

    async def async_get_message_callback(self) -> dict[str, Any]:
        """Return the developer account message callback settings."""
        data = await self.async_request_api(API_ENDPOINT_GET_MESSAGE_CALLBACK, {})
        return data if isinstance(data, dict) else {}

    async def async_get_play_token_key(self, device_id: str) -> str | None:
        """Return the play-token key for one device, or None when the cloud omits it."""
        data = await self.async_request_api(
            API_ENDPOINT_GET_PLAY_TOKEN_KEY,
            {PARAM_DEVICE_ID: device_id},
        )
        if not isinstance(data, dict):
            return None
        # playTokenV2 opens with the 32-byte playTokenKeyV2. playTokenKey is
        # a shorter key and does not decrypt that token.
        for field in ("playTokenKeyV2", "playTokenKey"):
            raw = data.get(field)
            if isinstance(raw, str) and raw.strip():
                return raw.strip()
        return None

    @property
    def access_token(self) -> str | None:
        return self._access_token
