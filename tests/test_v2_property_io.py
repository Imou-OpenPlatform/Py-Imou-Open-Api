"""V2 property.get / property.set switch and select paths."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pyimouapi2.capability.catalog import CapabilitySet, PropertyCapability
from pyimouapi2.const import (
    PARAM_CURRENT_OPTION,
    PARAM_STATE,
    PARAM_STATE_VARIANT,
    PARAM_V2_OUTPUT_FIELD,
    PARAM_V2_RAW_BY_OPTION,
    PARAM_V2_STRUCT_FIELD,
    PARAM_V2_TARGET_ID,
    STATE_VARIANT_ENUM,
    STATE_VARIANT_NUMERIC,
)
from pyimouapi2.device import ImouDeviceManager
from pyimouapi2.exceptions import ImouException
from pyimouapi2.ha_device import ImouHaDevice, ImouHaDeviceManager
from pyimouapi2.openapi import ImouOpenApiClient


@pytest.fixture
def ha_manager() -> ImouHaDeviceManager:
    client = ImouOpenApiClient("app", "secret", "api.example.com")
    return ImouHaDeviceManager(ImouDeviceManager(client))


def _switch_device() -> ImouHaDevice:
    device = ImouHaDevice("IPC1", "Cam", "Imou", "IPC", "1.0")
    device.set_product_id("pid")
    device.set_channel_id("0")
    device.switches["motion_detect"] = {
        PARAM_V2_TARGET_ID: "detection.motion.enabled",
        PARAM_STATE: False,
    }
    return device


def _property_capability_set(*target_ids: str) -> CapabilitySet:
    return CapabilitySet(
        properties={
            target_id: PropertyCapability(target_id, "rw", "struct")
            for target_id in target_ids
        },
        services=frozenset(),
        events=frozenset(),
    )


def test_storage_sensor_starts_without_a_fake_zero() -> None:
    """A missing read must not look like 0% used."""
    from pyimouapi2.capability.setup import configure_imou_ha_device_from_capability

    device = ImouHaDevice("NVR1", "Nvr", "Imou", "NVR", "1.0")
    device.set_channel_id("0")
    device.set_capability_ids({"storage.local.capacity"})
    configure_imou_ha_device_from_capability(
        device,
        CapabilitySet(
            properties={
                "storage.local.capacity": PropertyCapability(
                    "storage.local.capacity", "r", "array", scope="device"
                )
            },
            services=frozenset(),
            events=frozenset(),
        ),
    )
    assert device.sensors["storage_used"][PARAM_STATE] is None


@pytest.mark.asyncio
async def test_storage_read_omits_channel_when_map_says_device(
    ha_manager: ImouHaDeviceManager,
) -> None:
    """Gateway channels still read storage without a channel id."""
    device = ImouHaDevice("NVR1", "Nvr", "Imou", "NVR", "1.0")
    device.set_product_id("pid")
    device.set_channel_id("1")
    device.sensors["storage_used"] = {
        PARAM_V2_TARGET_ID: "storage.local.capacity",
        PARAM_STATE: None,
    }
    # capability.list may mark this as channel; the packaged map is device.
    device.set_capability_set(
        CapabilitySet(
            properties={
                "storage.local.capacity": PropertyCapability(
                    "storage.local.capacity", "r", "array", scope="channel"
                )
            },
            services=frozenset(),
            events=frozenset(),
        )
    )
    with patch(
        "pyimouapi2.ha_device.async_property_get", new_callable=AsyncMock
    ) as mock_get:
        mock_get.return_value = {
            "storage.local.capacity": [
                {
                    "totalBytes": 31449055232,
                    "usedBytes": 28806676480,
                    "storageState": "1",
                    "storageAbnormal": "1",
                    "index": 0,
                }
            ]
        }
        await ha_manager._async_update_v2_property_entities(device)

    mock_get.assert_awaited_once()
    assert mock_get.await_args.kwargs["channel_id"] is None
    assert device.sensors["storage_used"][PARAM_STATE] == 91


@pytest.mark.asyncio
async def test_property_poll_applies_when_channel_batch_returns_dv1026(
    ha_manager: ImouHaDeviceManager,
) -> None:
    """Unsupported linkage reads must not discard a successful device-scope batch."""
    device = ImouHaDevice("TP7", "Cam", "lechange", "TP7i", "1.0")
    device.set_channel_id("0")
    device.sensors["storage_used"] = {
        PARAM_V2_TARGET_ID: "storage.local.capacity",
        PARAM_STATE: None,
    }
    device.switches["linkage_siren"] = {
        PARAM_V2_TARGET_ID: "detection.siren.linkage",
        PARAM_STATE: False,
    }
    device.set_capability_set(
        CapabilitySet(
            properties={
                "storage.local.capacity": PropertyCapability(
                    "storage.local.capacity", "r", "array", scope="device"
                ),
                "detection.siren.linkage": PropertyCapability(
                    "detection.siren.linkage", "rw", "bool", scope="channel"
                ),
            },
            services=frozenset(),
            events=frozenset(),
        )
    )

    async def _fake_get(*_args, **kwargs):
        props = kwargs["properties"]
        if "storage.local.capacity" in props:
            return {
                "storage.local.capacity": [
                    {
                        "totalBytes": 31449055232,
                        "usedBytes": 29046341632,
                        "storageState": "1",
                        "storageAbnormal": "1",
                        "index": 0,
                    }
                ]
            }
        raise ImouException("unsupported", api_code="DV1026")

    with patch(
        "pyimouapi2.ha_device.async_property_get", new_callable=AsyncMock
    ) as mock_get:
        mock_get.side_effect = _fake_get
        await ha_manager._async_update_v2_property_entities(device)

    assert device.sensors["storage_used"][PARAM_STATE] == 92


@pytest.mark.asyncio
async def test_property_read_denylist_skips_unsupported_ids_on_later_polls(
    ha_manager: ImouHaDeviceManager,
) -> None:
    device = ImouHaDevice("TP7", "Cam", "lechange", "TP7i", "1.0")
    device.set_channel_id("0")
    device.sensors["storage_used"] = {
        PARAM_V2_TARGET_ID: "storage.local.capacity",
        PARAM_STATE: None,
    }
    device.switches["linkage_siren"] = {
        PARAM_V2_TARGET_ID: "detection.siren.linkage",
        PARAM_STATE: False,
    }
    device.set_capability_set(
        CapabilitySet(
            properties={
                "storage.local.capacity": PropertyCapability(
                    "storage.local.capacity", "r", "array", scope="device"
                ),
                "detection.siren.linkage": PropertyCapability(
                    "detection.siren.linkage", "rw", "bool", scope="channel"
                ),
            },
            services=frozenset(),
            events=frozenset(),
        )
    )

    async def _fake_get(*_args, **kwargs):
        props = kwargs["properties"]
        if "storage.local.capacity" in props:
            return {
                "storage.local.capacity": [
                    {
                        "totalBytes": 10,
                        "usedBytes": 9,
                        "storageState": "1",
                        "storageAbnormal": "1",
                        "index": 0,
                    }
                ]
            }
        raise ImouException("unsupported", api_code="DV1026")

    with patch(
        "pyimouapi2.ha_device.async_property_get", new_callable=AsyncMock
    ) as mock_get:
        mock_get.side_effect = _fake_get
        await ha_manager._async_update_v2_property_entities(device)
        first_count = mock_get.await_count
        await ha_manager._async_update_v2_property_entities(device)
        second_count = mock_get.await_count

    assert device.sensors["storage_used"][PARAM_STATE] == 90
    assert device.property_read_denied("channel", "detection.siren.linkage")
    assert second_count > first_count
    for call in mock_get.await_args_list[first_count:]:
        assert "detection.siren.linkage" not in call.kwargs["properties"]


@pytest.mark.asyncio
async def test_property_get_splits_batches_on_dv1026(
    ha_manager: ImouHaDeviceManager,
) -> None:
    """One bad property in a batch should not force one HTTP call per id."""
    device = _switch_device()
    device.switches["motion_detect"] = {
        PARAM_V2_TARGET_ID: "detection.motion.enabled",
        PARAM_STATE: False,
    }
    device.switches["ab_alarm_sound"] = {
        PARAM_V2_TARGET_ID: "detection.sound.enabled",
        PARAM_STATE: False,
    }
    device.switches["linkage_siren"] = {
        PARAM_V2_TARGET_ID: "detection.siren.linkage",
        PARAM_STATE: False,
    }
    device.set_capability_set(
        _property_capability_set(
            "detection.motion.enabled",
            "detection.sound.enabled",
            "detection.siren.linkage",
        )
    )
    call_counter = 0

    async def _fake_get(*_args, **kwargs):
        nonlocal call_counter
        call_counter += 1
        props = list(kwargs["properties"])
        if "detection.siren.linkage" in props and len(props) > 1:
            raise ImouException("unsupported", api_code="DV1026")
        if props == ["detection.siren.linkage"]:
            raise ImouException("unsupported", api_code="DV1026")
        return dict.fromkeys(props, 1)

    with patch(
        "pyimouapi2.ha_device.async_property_get", new_callable=AsyncMock
    ) as mock_get:
        mock_get.side_effect = _fake_get
        await ha_manager._async_update_v2_property_entities(device)

    assert device.switches["motion_detect"][PARAM_STATE] is True
    assert device.switches["ab_alarm_sound"][PARAM_STATE] is True
    assert call_counter <= 5
    assert device.property_read_denied("channel", "detection.siren.linkage")


@pytest.mark.asyncio
async def test_property_entities_still_polled_when_capability_lists_them_as_services(
    ha_manager: ImouHaDeviceManager,
) -> None:
    """PaaS rows may list ids under services only; property.get still works."""
    device = ImouHaDevice("TP7", "Cam", "lechange", "TP7i", "1.0")
    device.sensors["storage_used"] = {
        PARAM_V2_TARGET_ID: "storage.local.capacity",
        PARAM_STATE: None,
    }
    device.switches["play_sound"] = {
        PARAM_V2_TARGET_ID: "audio.prompt.enabled",
        PARAM_STATE: False,
    }
    device.switches["light"] = {
        PARAM_V2_TARGET_ID: "light.indicator.enabled",
        PARAM_STATE: False,
    }
    device.set_capability_set(
        CapabilitySet(
            properties={},
            services=frozenset(
                {
                    "storage.local.capacity",
                    "audio.prompt.enabled",
                    "light.indicator.enabled",
                }
            ),
            events=frozenset(),
        )
    )
    with patch(
        "pyimouapi2.ha_device.async_property_get", new_callable=AsyncMock
    ) as mock_get:
        mock_get.return_value = {
            "audio.prompt.enabled": 1,
            "light.indicator.enabled": 1,
            "storage.local.capacity": [
                {
                    "totalBytes": 31449055232,
                    "usedBytes": 28889776128,
                    "storageState": "1",
                    "storageAbnormal": "1",
                    "index": 0,
                }
            ],
        }
        await ha_manager._async_update_v2_property_entities(device)

    assert mock_get.await_count >= 1
    assert device.sensors["storage_used"][PARAM_STATE] == 91
    assert device.switches["play_sound"][PARAM_STATE] is True
    assert device.switches["light"][PARAM_STATE] is True


def test_storage_capacity_list_becomes_a_used_percentage() -> None:
    """storage.local.capacity is a list of byte counts, not a percentage."""
    device = _switch_device()
    device.sensors["storage_used"] = {
        PARAM_V2_TARGET_ID: "storage.local.capacity",
        PARAM_STATE: "0",
    }
    device.set_capability_set(_property_capability_set("storage.local.capacity"))
    manager = ImouHaDeviceManager(MagicMock())

    changed = manager.apply_property_values(
        device,
        {
            "storage.local.capacity": [
                {
                    "totalBytes": 31256674304,
                    "usedBytes": 14181138432,
                    "storageState": "1",
                    "index": 0,
                }
            ]
        },
    )

    assert changed is True
    assert device.sensors["storage_used"][PARAM_STATE] == 45
    assert device.sensors["storage_used"][PARAM_STATE_VARIANT] == STATE_VARIANT_NUMERIC


def test_storage_fault_becomes_a_status_instead_of_a_percentage() -> None:
    """A card with no size keeps its fault instead of an unknown percentage."""
    device = _switch_device()
    device.sensors["storage_used"] = {
        PARAM_V2_TARGET_ID: "storage.local.capacity",
        PARAM_STATE: None,
    }
    device.set_capability_set(_property_capability_set("storage.local.capacity"))
    manager = ImouHaDeviceManager(MagicMock())

    manager.apply_property_values(
        device,
        {
            "storage.local.capacity": [
                {
                    "totalBytes": 0,
                    "usedBytes": 0,
                    "storageState": "2",
                    "storageAbnormal": "7",
                    "index": 0,
                }
            ]
        },
    )

    assert device.sensors["storage_used"][PARAM_STATE] == "mount_failed"
    assert device.sensors["storage_used"][PARAM_STATE_VARIANT] == STATE_VARIANT_ENUM


def test_missing_storage_card_is_no_card() -> None:
    device = _switch_device()
    device.sensors["storage_used"] = {
        PARAM_V2_TARGET_ID: "storage.local.capacity",
        PARAM_STATE: None,
    }
    device.set_capability_set(_property_capability_set("storage.local.capacity"))
    manager = ImouHaDeviceManager(MagicMock())

    manager.apply_property_values(
        device,
        {
            "storage.local.capacity": [
                {
                    "totalBytes": 0,
                    "usedBytes": 0,
                    "storageState": "0",
                    "storageAbnormal": "1",
                    "index": 0,
                }
            ]
        },
    )

    assert device.sensors["storage_used"][PARAM_STATE] == "no_card"


def test_apply_property_values_updates_supported_entity_types() -> None:
    device = _switch_device()
    device.switches["motion_detect"][PARAM_V2_TARGET_ID] = "motion.enabled"
    device.sensors["temperature"] = {
        PARAM_V2_TARGET_ID: "environment.temperature",
        PARAM_STATE: None,
    }
    device.selects["mode"] = {
        PARAM_V2_TARGET_ID: "working.mode",
        PARAM_CURRENT_OPTION: "off",
        PARAM_V2_RAW_BY_OPTION: {"off": 0, "automatic": 2},
    }
    device.set_capability_set(
        _property_capability_set(
            "motion.enabled", "environment.temperature", "working.mode"
        )
    )
    manager = ImouHaDeviceManager(MagicMock())

    changed = manager.apply_property_values(
        device,
        {
            "motion.enabled": {"enabled": 1},
            "environment.temperature": 23.5,
            "working.mode": 2,
        },
    )

    assert changed is True
    assert device.switches["motion_detect"][PARAM_STATE] is True
    assert device.sensors["temperature"][PARAM_STATE] == 23.5
    assert device.selects["mode"][PARAM_CURRENT_OPTION] == "automatic"


def test_apply_property_values_ignores_normalized_equivalent_entity_values() -> None:
    """Equivalent scalar, bool, enum, struct, and text values are unchanged."""
    device = _switch_device()
    device.switches["motion_detect"] = {
        PARAM_V2_TARGET_ID: "motion.enabled",
        PARAM_STATE: True,
    }
    device.binary_sensors["door"] = {
        PARAM_V2_TARGET_ID: "door.state",
        PARAM_V2_STRUCT_FIELD: "active",
        PARAM_STATE: False,
    }
    device.sensors["temperature_current"] = {
        PARAM_V2_TARGET_ID: "environment.temperature",
        PARAM_STATE: 23.5,
        PARAM_STATE_VARIANT: STATE_VARIANT_NUMERIC,
    }
    device.selects["mode"] = {
        PARAM_V2_TARGET_ID: "working.mode",
        PARAM_CURRENT_OPTION: "automatic",
        PARAM_V2_RAW_BY_OPTION: {"off": 0, "automatic": 2},
    }
    device.texts["count"] = {
        PARAM_V2_TARGET_ID: "counter.value",
        PARAM_STATE: "7",
    }
    device.set_capability_set(
        _property_capability_set(
            "motion.enabled",
            "door.state",
            "environment.temperature",
            "working.mode",
            "counter.value",
        )
    )
    manager = ImouHaDeviceManager(MagicMock())

    changed = manager.apply_property_values(
        device,
        {
            "motion.enabled": {"enabled": 1},
            "door.state": {"active": "0"},
            "environment.temperature": "23.5",
            "working.mode": "2",
            "counter.value": 7,
        },
    )

    assert changed is False


def test_apply_property_values_reports_none_to_value_as_changed() -> None:
    device = _switch_device()
    device.sensors["temperature_current"] = {
        PARAM_V2_TARGET_ID: "environment.temperature",
        PARAM_STATE: None,
    }
    device.set_capability_set(_property_capability_set("environment.temperature"))
    manager = ImouHaDeviceManager(MagicMock())

    assert (
        manager.apply_property_values(device, {"environment.temperature": "23.5"})
        is True
    )
    assert device.sensors["temperature_current"][PARAM_STATE] == 23.5


def test_apply_property_values_does_not_confuse_bool_with_numeric_enum() -> None:
    device = _switch_device()
    device.selects["mode"] = {
        PARAM_V2_TARGET_ID: "working.mode",
        PARAM_CURRENT_OPTION: "off",
        PARAM_V2_RAW_BY_OPTION: {"off": 0, "automatic": 1},
    }
    device.set_capability_set(_property_capability_set("working.mode"))
    manager = ImouHaDeviceManager(MagicMock())

    assert manager.apply_property_values(device, {"working.mode": True}) is False
    assert device.selects["mode"][PARAM_CURRENT_OPTION] == "off"


@pytest.mark.parametrize(
    ("values", "entity"),
    [
        ({"motion.enabled": {"unexpected": 1}}, "switch"),
        ({"working.mode": 99}, "select"),
    ],
)
def test_apply_property_values_rejects_invalid_values(
    values: dict[str, object], entity: str
) -> None:
    device = _switch_device()
    device.switches["motion_detect"][PARAM_V2_TARGET_ID] = "motion.enabled"
    device.selects["mode"] = {
        PARAM_V2_TARGET_ID: "working.mode",
        PARAM_CURRENT_OPTION: "off",
        PARAM_V2_RAW_BY_OPTION: {"off": 0, "automatic": 2},
    }
    device.set_capability_set(
        _property_capability_set("motion.enabled", "working.mode")
    )
    manager = ImouHaDeviceManager(MagicMock())

    assert manager.apply_property_values(device, values) is False
    if entity == "switch":
        assert device.switches["motion_detect"][PARAM_STATE] is False
    else:
        assert device.selects["mode"][PARAM_CURRENT_OPTION] == "off"


def test_apply_property_values_ignores_property_missing_from_capability() -> None:
    device = _switch_device()
    device.set_capability_set(_property_capability_set("another.property"))
    manager = ImouHaDeviceManager(MagicMock())

    assert (
        manager.apply_property_values(device, {"detection.motion.enabled": 1}) is False
    )
    assert device.switches["motion_detect"][PARAM_STATE] is False


def test_apply_property_values_accepts_page_capability_id_without_detail() -> None:
    device = _switch_device()
    device.set_capability_ids({"detection.motion.enabled"})
    manager = ImouHaDeviceManager(MagicMock())

    assert (
        manager.apply_property_values(device, {"detection.motion.enabled": 1}) is True
    )
    assert device.switches["motion_detect"][PARAM_STATE] is True


@pytest.mark.asyncio
async def test_switch_operation_uses_property_set(
    ha_manager: ImouHaDeviceManager,
) -> None:
    device = _switch_device()
    with patch(
        "pyimouapi2.ha_device.async_property_set", new_callable=AsyncMock
    ) as mock_set:
        await ha_manager.async_switch_operation(device, "motion_detect", True)
    mock_set.assert_awaited_once()
    kwargs = mock_set.await_args.kwargs
    assert kwargs["properties"] == {"detection.motion.enabled": 1}
    assert device.switches["motion_detect"][PARAM_STATE] is True


@pytest.mark.asyncio
async def test_update_v2_property_entities_reads_batch(
    ha_manager: ImouHaDeviceManager,
) -> None:
    device = _switch_device()
    with patch(
        "pyimouapi2.ha_device.async_property_get", new_callable=AsyncMock
    ) as mock_get:
        mock_get.return_value = {"detection.motion.enabled": 1}
        await ha_manager._async_update_v2_property_entities(device)
    mock_get.assert_awaited_once_with(
        ha_manager.delegate.api_client,
        device_id="IPC1",
        channel_id="0",
        product_id="pid",
        properties=["detection.motion.enabled"],
    )
    assert device.switches["motion_detect"][PARAM_STATE] is True


@pytest.mark.asyncio
async def test_property_get_skips_service_commands(
    ha_manager: ImouHaDeviceManager,
) -> None:
    """A select that invokes a service is not sent to property.get."""
    device = _switch_device()
    device.selects["collection_point"] = {
        PARAM_V2_TARGET_ID: "ptz.preset.goto",
        PARAM_CURRENT_OPTION: "select_collection_point",
    }
    device.set_capability_set(
        CapabilitySet(
            properties={
                "detection.motion.enabled": PropertyCapability(
                    "detection.motion.enabled", "rw", "int"
                )
            },
            services=frozenset({"ptz.preset.goto", "ptz.preset.list"}),
            events=frozenset(),
        )
    )
    with patch(
        "pyimouapi2.ha_device.async_property_get", new_callable=AsyncMock
    ) as mock_get:
        mock_get.return_value = {"detection.motion.enabled": 1}
        await ha_manager._async_update_v2_property_entities(device)
    assert mock_get.await_args.kwargs["properties"] == ["detection.motion.enabled"]


@pytest.mark.asyncio
async def test_property_get_splits_device_and_channel_scope(
    ha_manager: ImouHaDeviceManager,
) -> None:
    """Device-level and channel-level properties are read in separate calls."""
    device = _switch_device()
    device.switches["prompt"] = {
        PARAM_V2_TARGET_ID: "audio.prompt.enabled",
        PARAM_STATE: False,
    }
    device.set_capability_set(
        CapabilitySet(
            properties={
                "detection.motion.enabled": PropertyCapability(
                    "detection.motion.enabled", "rw", "int", scope="channel"
                ),
                "audio.prompt.enabled": PropertyCapability(
                    "audio.prompt.enabled", "rw", "int", scope="device"
                ),
            },
            services=frozenset(),
            events=frozenset(),
        )
    )
    with patch(
        "pyimouapi2.ha_device.async_property_get", new_callable=AsyncMock
    ) as mock_get:
        mock_get.return_value = {}
        await ha_manager._async_update_v2_property_entities(device)
    calls = [
        (call.kwargs["channel_id"], call.kwargs["properties"])
        for call in mock_get.await_args_list
    ]
    assert calls == [
        ("0", ["detection.motion.enabled"]),
        (None, ["audio.prompt.enabled"]),
    ]


@pytest.mark.asyncio
async def test_switch_set_omits_channel_for_device_scope(
    ha_manager: ImouHaDeviceManager,
) -> None:
    """A device-scope switch is written without a channel id."""
    device = _switch_device()
    device.switches["prompt"] = {
        PARAM_V2_TARGET_ID: "audio.prompt.enabled",
        PARAM_STATE: False,
    }
    device.set_capability_set(
        CapabilitySet(
            properties={
                "audio.prompt.enabled": PropertyCapability(
                    "audio.prompt.enabled", "rw", "int", scope="device"
                )
            },
            services=frozenset(),
            events=frozenset(),
        )
    )
    with patch(
        "pyimouapi2.ha_device.async_property_set", new_callable=AsyncMock
    ) as mock_set:
        await ha_manager.async_switch_operation(device, "prompt", True)
    assert mock_set.await_args.kwargs["channel_id"] is None
    assert mock_set.await_args.kwargs["properties"] == {"audio.prompt.enabled": 1}


@pytest.mark.asyncio
async def test_property_get_skips_write_only(
    ha_manager: ImouHaDeviceManager,
) -> None:
    """A command that cannot be read must not go out in property.get."""
    device = _switch_device()
    device.switches["siren"] = {
        PARAM_V2_TARGET_ID: "detection.siren.start",
        PARAM_STATE: False,
    }
    device.set_capability_set(
        CapabilitySet(
            properties={
                "detection.motion.enabled": PropertyCapability(
                    "detection.motion.enabled", "rw", "int"
                ),
                "detection.siren.start": PropertyCapability(
                    "detection.siren.start", "w", "int"
                ),
            },
            services=frozenset(),
            events=frozenset(),
        )
    )
    with patch(
        "pyimouapi2.ha_device.async_property_get", new_callable=AsyncMock
    ) as mock_get:
        mock_get.return_value = {"detection.motion.enabled": 1}
        await ha_manager._async_update_v2_property_entities(device)
    assert mock_get.await_args.kwargs["properties"] == ["detection.motion.enabled"]


@pytest.mark.asyncio
async def test_property_set_splits_device_and_channel_scope(
    ha_manager: ImouHaDeviceManager,
) -> None:
    """One write must not send a device property and a channel property together."""
    device = _switch_device()
    device.set_capability_set(
        CapabilitySet(
            properties={
                "detection.motion.enabled": PropertyCapability(
                    "detection.motion.enabled", "rw", "int", scope="channel"
                ),
                "audio.prompt.enabled": PropertyCapability(
                    "audio.prompt.enabled", "rw", "int", scope="device"
                ),
            },
            services=frozenset(),
            events=frozenset(),
        )
    )
    with patch(
        "pyimouapi2.ha_device.async_property_set", new_callable=AsyncMock
    ) as mock_set:
        await ha_manager._async_set_scoped_properties(
            device,
            {"detection.motion.enabled": 1, "audio.prompt.enabled": 0},
        )
    calls = {
        (
            call.kwargs["channel_id"],
            tuple(call.kwargs["properties"].items()),
        )
        for call in mock_set.await_args_list
    }
    assert calls == {
        ("0", (("detection.motion.enabled", 1),)),
        (None, (("audio.prompt.enabled", 0),)),
    }


@pytest.mark.asyncio
async def test_property_set_splits_scopes_when_device_has_no_channel(
    ha_manager: ImouHaDeviceManager,
) -> None:
    """A lamp has no channel. Mixed scopes still leave in two requests."""
    device = ImouHaDevice("LAMP1", "Bulb", "Imou", "Lamp", "1.0")
    device.set_product_id("pid")
    device.set_capability_set(
        CapabilitySet(
            properties={
                "control.outlet.enabled": PropertyCapability(
                    "control.outlet.enabled", "rw", "int", scope="device"
                ),
                "light.white.mode": PropertyCapability(
                    "light.white.mode", "rw", "int", scope="channel"
                ),
                "light.white.hue": PropertyCapability(
                    "light.white.hue", "rw", "int", scope="channel"
                ),
            },
            services=frozenset(),
            events=frozenset(),
        )
    )
    with patch(
        "pyimouapi2.ha_device.async_property_set", new_callable=AsyncMock
    ) as mock_set:
        await ha_manager._async_set_scoped_properties(
            device,
            {
                "control.outlet.enabled": 1,
                "light.white.mode": 1,
                "light.white.hue": 53,
            },
        )
    calls = {
        (
            call.kwargs["channel_id"],
            tuple(sorted(call.kwargs["properties"].items())),
        )
        for call in mock_set.await_args_list
    }
    assert device.channel_id is None
    assert calls == {
        (None, (("control.outlet.enabled", 1),)),
        (None, (("light.white.hue", 53), ("light.white.mode", 1))),
    }


@pytest.mark.asyncio
async def test_service_read_omits_channel_for_device_scope(
    ha_manager: ImouHaDeviceManager,
) -> None:
    """A device-scope service is invoked without a channel id."""
    device = _switch_device()
    device.sensors["power"] = {
        PARAM_V2_TARGET_ID: "power.outlet.read",
        PARAM_V2_OUTPUT_FIELD: "power",
        PARAM_STATE: "unknown",
    }
    device.set_capability_set(
        CapabilitySet(
            properties={},
            services=frozenset({"power.outlet.read"}),
            events=frozenset(),
            service_scopes={"power.outlet.read": "device"},
        )
    )
    with patch(
        "pyimouapi2.ha_device.async_service_invoke", new_callable=AsyncMock
    ) as mock_invoke:
        mock_invoke.return_value = {"outputData": {"power": 12}}
        await ha_manager._async_update_v2_service_entities(device)
    assert mock_invoke.await_args.kwargs["channel_id"] is None
    assert mock_invoke.await_args.kwargs["service_id"] == "power.outlet.read"


def test_apply_identity_copies_play_token() -> None:
    current = ImouHaDevice("IPC1", "Old", "Imou", "IPC", "1.0")
    fresh = ImouHaDevice("IPC1", "New", "Imou", "IPC", "2.0")
    fresh.set_play_token_v2("token-v2")
    current.apply_identity(fresh)
    assert current.play_token_v2 == "token-v2"
    assert current.device_name == "New"


@pytest.mark.asyncio
async def test_update_paas_v2_property_entities_omits_product_id(
    ha_manager: ImouHaDeviceManager,
) -> None:
    device = _switch_device()
    device.set_product_id(None)
    with patch(
        "pyimouapi2.ha_device.async_property_get", new_callable=AsyncMock
    ) as mock_get:
        mock_get.return_value = {"detection.motion.enabled": 1}
        await ha_manager._async_update_v2_property_entities(device)
    mock_get.assert_awaited_once_with(
        ha_manager.delegate.api_client,
        device_id="IPC1",
        channel_id="0",
        product_id=None,
        properties=["detection.motion.enabled"],
    )


@pytest.mark.asyncio
async def test_unknown_scopes_are_read_one_property_at_a_time(
    ha_manager: ImouHaDeviceManager,
) -> None:
    device = ImouHaDevice("LAMP1", "Bulb", "Imou", "CL2B", "1")
    device.set_product_id("PID")
    device.switches["switch"] = {
        PARAM_V2_TARGET_ID: "control.outlet.enabled",
        PARAM_STATE: False,
    }
    device.switches["brightness"] = {
        PARAM_V2_TARGET_ID: "light.white.level",
        PARAM_STATE: False,
    }
    with patch(
        "pyimouapi2.ha_device.async_property_get", new_callable=AsyncMock
    ) as mock_get:
        mock_get.return_value = {}
        await ha_manager._async_update_v2_property_entities(device)
    assert [call.kwargs["channel_id"] for call in mock_get.await_args_list] == [
        None,
        None,
    ]
    assert [call.kwargs["properties"] for call in mock_get.await_args_list] == [
        ["control.outlet.enabled"],
        ["light.white.level"],
    ]


@pytest.mark.asyncio
async def test_unknown_scopes_are_written_one_property_at_a_time(
    ha_manager: ImouHaDeviceManager,
) -> None:
    device = ImouHaDevice("LAMP1", "Bulb", "Imou", "CL2B", "1")
    device.set_product_id("PID")
    with patch(
        "pyimouapi2.ha_device.async_property_set", new_callable=AsyncMock
    ) as mock_set:
        await ha_manager._async_set_scoped_properties(
            device,
            {"control.outlet.enabled": 1, "light.white.level": 40},
        )
    assert [call.kwargs["channel_id"] for call in mock_set.await_args_list] == [
        None,
        None,
    ]
    assert [call.kwargs["properties"] for call in mock_set.await_args_list] == [
        {"control.outlet.enabled": 1},
        {"light.white.level": 40},
    ]


@pytest.mark.asyncio
async def test_write_only_property_is_skipped_and_missing_detail_is_read(
    ha_manager: ImouHaDeviceManager,
) -> None:
    device = _switch_device()
    device.switches["prompt"] = {
        PARAM_V2_TARGET_ID: "audio.prompt.enabled",
        PARAM_STATE: False,
    }
    device.set_capability_set(
        CapabilitySet(
            properties={
                "detection.motion.enabled": PropertyCapability(
                    "detection.motion.enabled", "w", "int", scope="channel"
                ),
            },
            services=frozenset(),
            events=frozenset(),
        )
    )
    with patch(
        "pyimouapi2.ha_device.async_property_get", new_callable=AsyncMock
    ) as mock_get:
        mock_get.return_value = {"audio.prompt.enabled": 1}
        await ha_manager._async_update_v2_property_entities(device)
    mock_get.assert_awaited_once()
    assert mock_get.await_args.kwargs["properties"] == ["audio.prompt.enabled"]
    assert mock_get.await_args.kwargs["channel_id"] == "0"


def test_replace_capabilities_updates_alarm_panel_metadata_preserving_state() -> None:
    current = ImouHaDevice("DEV1", "Cam", "Imou", "A1", "1.0")
    current.alarm_control_panel = {
        "v2_target_id": "alarm.mode.old",
        "state": "armed_away",
    }
    fresh = ImouHaDevice("DEV1", "Cam", "Imou", "A1", "1.0")
    fresh.alarm_control_panel = {
        "v2_target_id": "alarm.mode.new",
        "supported": ["armed_away", "disarmed"],
    }

    current.replace_capabilities(fresh)

    assert current.alarm_control_panel == {
        "v2_target_id": "alarm.mode.new",
        "supported": ["armed_away", "disarmed"],
        "state": "armed_away",
    }


@pytest.mark.asyncio
async def test_collection_point_select_retries_on_dormant_write(
    ha_manager: ImouHaDeviceManager,
) -> None:
    from pyimouapi2.const import PARAM_STATUS
    from pyimouapi2.exceptions import RequestFailedException

    device = _switch_device()
    device.sensors[PARAM_STATUS] = {PARAM_STATE: "sleep"}
    device.selects["collection_point"] = {
        PARAM_V2_TARGET_ID: "ptz.preset.goto",
        PARAM_CURRENT_OPTION: "select_collection_point",
    }
    ha_manager.set_dormant_write_retry_wait_seconds(0)
    with (
        patch(
            "pyimouapi2.ha_device.async_service_invoke",
            new_callable=AsyncMock,
            side_effect=[RequestFailedException("device sleep", api_code="DV1026"), {}],
        ) as mock_invoke,
        patch(
            "pyimouapi2.dormant_retry.asyncio.sleep", new_callable=AsyncMock
        ) as mock_sleep,
    ):
        await ha_manager._async_select_collection_point_option(device, "gate")

    assert mock_invoke.await_count == 2
    mock_sleep.assert_awaited_once()


@pytest.mark.asyncio
async def test_capability_list_cache_invalidates_when_capability_ids_change(
    ha_manager: ImouHaDeviceManager,
) -> None:
    from unittest.mock import MagicMock

    raw_device = MagicMock()
    raw_device.device_id = "DEV1"
    raw_device.product_id = "PID1"
    raw_device.is_ipc = False
    raw_device.capability_ids = ("detection.motion.enabled",)
    ha_device = ImouHaDevice("DEV1", "Cam", "Imou", "A1", "1.0")
    ha_device.set_product_id("PID1")

    first_cap = CapabilitySet(properties={}, services=frozenset(), events=frozenset())
    second_cap = CapabilitySet(
        properties={
            "detection.human.enabled": PropertyCapability(
                "detection.human.enabled", "rw", "int"
            )
        },
        services=frozenset(),
        events=frozenset(),
    )

    with patch(
        "pyimouapi2.ha_device.async_capability_list",
        new_callable=AsyncMock,
        side_effect=[first_cap, second_cap],
    ) as mock_list:
        await ha_manager._async_try_configure_by_capability(raw_device, None, ha_device)
        await ha_manager._async_try_configure_by_capability(raw_device, None, ha_device)
        assert mock_list.await_count == 1
        assert ha_device.capability_set is first_cap

        raw_device.capability_ids = (
            "detection.motion.enabled",
            "detection.human.enabled",
        )
        await ha_manager._async_try_configure_by_capability(raw_device, None, ha_device)
        assert mock_list.await_count == 2
        assert ha_device.capability_set is second_cap


@pytest.mark.asyncio
async def test_capability_list_refresh_failure_keeps_existing_scopes_and_retries(
    ha_manager: ImouHaDeviceManager,
) -> None:
    from unittest.mock import MagicMock

    from pyimouapi2.exceptions import RequestFailedException

    service = "ptz.preset.goto"
    raw_device = MagicMock()
    raw_device.device_id = "DEV1"
    raw_device.product_id = "PID1"
    raw_device.is_ipc = True
    raw_device.capability_ids = (service, "detection.motion.enabled")
    channel = MagicMock()
    channel.channel_id = "0"
    channel.capability_ids = ()

    initial_cap = CapabilitySet(
        properties={
            "detection.motion.enabled": PropertyCapability(
                "detection.motion.enabled", "rw", "int", scope="channel"
            )
        },
        services=frozenset({service}),
        events=frozenset(),
        service_scopes={service: "device"},
    )
    refreshed_cap = CapabilitySet(
        properties={},
        services=frozenset({service}),
        events=frozenset(),
        service_scopes={service: "device"},
    )

    current = ImouHaDevice("DEV1", "Cam", "Imou", "A1", "1.0")
    current.set_product_id("PID1")
    current.set_channel_id("0")
    current.set_is_ipc(True)

    fresh_fail = ImouHaDevice("DEV1", "Cam", "Imou", "A1", "1.0")
    fresh_fail.set_product_id("PID1")
    fresh_fail.set_channel_id("0")
    fresh_fail.set_is_ipc(True)

    fresh_ok = ImouHaDevice("DEV1", "Cam", "Imou", "A1", "1.0")
    fresh_ok.set_product_id("PID1")
    fresh_ok.set_channel_id("0")
    fresh_ok.set_is_ipc(True)

    with patch(
        "pyimouapi2.ha_device.async_capability_list",
        new_callable=AsyncMock,
        side_effect=[
            initial_cap,
            RequestFailedException("temporary failure"),
            refreshed_cap,
        ],
    ) as mock_list:
        await ha_manager._async_try_configure_by_capability(
            raw_device, channel, current
        )
        assert ha_manager._channel_id_for_service(current, service) is None

        raw_device.capability_ids = (service,)
        await ha_manager._async_try_configure_by_capability(
            raw_device, channel, fresh_fail
        )
        current.replace_capabilities(fresh_fail)
        assert ha_manager._channel_id_for_service(current, service) is None
        assert current.capability_set is not None
        assert "detection.motion.enabled" not in current.capability_set.properties

        await ha_manager._async_try_configure_by_capability(
            raw_device, channel, fresh_ok
        )
        assert mock_list.await_count == 3
        assert fresh_ok.capability_set is refreshed_cap
