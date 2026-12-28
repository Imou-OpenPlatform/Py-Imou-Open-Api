"""Retry user-initiated writes once when the device status is Sleep."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from .const import (
    ERROR_CODE_DEVICE_OFFLINE,
    ERROR_CODE_DEVICE_SLEEPING,
    ERROR_CODE_DEVICE_WRITE_ASLEEP,
    PARAM_STATE,
    PARAM_STATUS,
)
from .exceptions import InvalidAppIdOrSecretException, RequestFailedException

_LOGGER = logging.getLogger(__name__)

DEVICE_STATUS_SLEEP = "sleep"

# Seconds to wait before retrying a control write on a sleeping device.
DORMANT_WRITE_RETRY_WAIT_SECONDS = 5

# Platform codes seen when a dormant device cannot accept a write yet.
DORMANT_WRITE_RETRY_ERROR_CODES = frozenset(
    {
        ERROR_CODE_DEVICE_SLEEPING,
        ERROR_CODE_DEVICE_OFFLINE,
        ERROR_CODE_DEVICE_WRITE_ASLEEP,
        "DV1026",
    }
)


def device_is_sleeping(device: Any) -> bool:
    """Return True when the status sensor reports sleep."""
    status_sensor = device.sensors.get(PARAM_STATUS)
    return (
        isinstance(status_sensor, dict)
        and status_sensor.get(PARAM_STATE) == DEVICE_STATUS_SLEEP
    )


def is_dormant_retryable_error(exc: BaseException) -> bool:
    """Return True when the platform error may clear after a short wait."""
    if not isinstance(exc, RequestFailedException):
        return False
    return exc.api_code in DORMANT_WRITE_RETRY_ERROR_CODES


async def async_dormant_write_retry(
    device: Any,
    operation: Callable[[], Awaitable[None]],
    *,
    wait_seconds: int = DORMANT_WRITE_RETRY_WAIT_SECONDS,
) -> None:
    """Run a control write; on asleep-device failure, wait and retry once."""
    try:
        await operation()
    except InvalidAppIdOrSecretException:
        raise
    except RequestFailedException as first:
        if not (device_is_sleeping(device) and is_dormant_retryable_error(first)):
            raise
        _LOGGER.debug(
            "Control write for %s failed while asleep (%s); retrying after %ss",
            device.device_name,
            first.message,
            wait_seconds,
        )
        await asyncio.sleep(wait_seconds)
        await operation()
