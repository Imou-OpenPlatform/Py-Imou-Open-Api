"""Tests for legacy controlLocationPTZ API helper."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from pyimouapi2.const import API_ENDPOINT_CONTROL_LOCATION_PTZ
from pyimouapi2.device import ImouDeviceManager
from pyimouapi2.ha_device import ImouHaDevice, ImouHaDeviceManager


@pytest.mark.asyncio
async def test_device_manager_control_location_ptz_calls_endpoint() -> None:
    api = AsyncMock()
    api.async_request_api.return_value = {}
    manager = ImouDeviceManager(api)

    await manager.async_control_location_ptz("dev-1", "1", -0.5, 0.25, 0.0)

    api.async_request_api.assert_awaited_once_with(
        API_ENDPOINT_CONTROL_LOCATION_PTZ,
        {"deviceId": "dev-1", "channelId": "1", "h": -0.5, "v": 0.25, "z": 0.0},
    )


@pytest.mark.asyncio
async def test_device_manager_control_location_ptz_defaults_channel_to_zero() -> None:
    api = AsyncMock()
    api.async_request_api.return_value = {}
    manager = ImouDeviceManager(api)

    await manager.async_control_location_ptz("dev-1", None, 0, 0, 1)

    api.async_request_api.assert_awaited_once_with(
        API_ENDPOINT_CONTROL_LOCATION_PTZ,
        {"deviceId": "dev-1", "channelId": "0", "h": 0.0, "v": 0.0, "z": 1.0},
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("h", "v", "z"),
    [
        (-1.1, 0.0, 0.0),
        (1.1, 0.0, 0.0),
        (0.0, -1.1, 0.0),
        (0.0, 1.1, 0.0),
        (0.0, 0.0, -0.1),
        (0.0, 0.0, 1.1),
    ],
)
async def test_device_manager_control_location_ptz_validates_range(
    h: float, v: float, z: float
) -> None:
    api = AsyncMock()
    manager = ImouDeviceManager(api)

    with pytest.raises(ValueError):
        await manager.async_control_location_ptz("dev-1", "0", h, v, z)

    api.async_request_api.assert_not_called()


@pytest.mark.asyncio
async def test_ha_device_manager_control_location_ptz_delegates() -> None:
    delegate = AsyncMock()
    manager = ImouHaDeviceManager(delegate, dormant_write_retry_wait_seconds=0)
    device = ImouHaDevice("dev-1", "Ranger", "Imou", "IPC-A22", "1.0")
    device.set_channel_id("0")

    await manager.async_control_location_ptz(device, 0.2, -0.3, 0.5)

    delegate.async_control_location_ptz.assert_awaited_once_with(
        "dev-1", "0", 0.2, -0.3, 0.5
    )
