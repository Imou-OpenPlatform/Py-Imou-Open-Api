"""createDeviceFlvLive parsing."""

from unittest.mock import AsyncMock

import pytest
from pyimouapi2.playback.flv import (
    async_create_device_record_flv,
    is_flv_playback_url,
    parse_record_flv_urls,
)


def test_is_flv_playback_url() -> None:
    assert is_flv_playback_url(
        "https://flvproxy.lechange.com:7088/vod/abc.flv?expire=1&digest=x"
    )
    assert not is_flv_playback_url("https://example.test/vod/abc.m3u8")


def test_parse_record_flv_urls_prefers_hd() -> None:
    url, _ = parse_record_flv_urls(
        {
            "flv": "https://a/sd.flv?x=1",
            "flvHD": "https://a/hd.flv?x=1",
        },
        prefer_hd=True,
    )
    assert url == "https://a/hd.flv?x=1"


@pytest.mark.asyncio
async def test_create_device_record_flv_rejects_invalid_record_type() -> None:
    client = AsyncMock()
    with pytest.raises(ValueError, match="Unsupported record_type"):
        await async_create_device_record_flv(
            client,
            device_id="SN1",
            channel_id="0",
            begin_time="2026-01-01 00:00:00",
            end_time="2026-01-01 00:05:00",
            record_type="invalidRecord",
        )
    client.async_request_api.assert_not_called()
