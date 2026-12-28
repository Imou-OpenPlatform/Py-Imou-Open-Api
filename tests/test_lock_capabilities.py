"""Tests for smart-lock battery, prompt volume, night vision, DND, and distance."""

from __future__ import annotations

from unittest.mock import MagicMock

from pyimouapi2.capability.catalog import CapabilitySet, EnumOption, PropertyCapability
from pyimouapi2.capability.setup import configure_imou_ha_device_from_capability
from pyimouapi2.const import (
    PARAM_BATTERY,
    PARAM_BATTERY_LOCK,
    PARAM_CURRENT_OPTION,
    PARAM_MOTION_DISTANCE,
    PARAM_NIGHT_VISION,
    PARAM_OPTIONS,
    PARAM_PROMPT_VOLUME,
    PARAM_RINGER_DND,
    PARAM_STATE,
)
from pyimouapi2.ha_device import ImouHaDevice, ImouHaDeviceManager


def _make_lock_device() -> ImouHaDevice:
    device = ImouHaDevice("LOCK1", "Door Lock", "Imou", "LC-V8i-Pro", "1.0")
    device.set_product_id("7PDPK948")
    device.set_product_device_type("DoorLock")
    device.set_channel_id("0")
    cap_ids = frozenset(
        {
            "power.battery.info",
            "audio.prompt.level",
            "audio.dnd.ringer",
            "image.night.enabled",
            "detection.motion.distance",
        }
    )
    device.set_capability_ids(cap_ids)
    detail = CapabilitySet(
        properties={
            "power.battery.info": PropertyCapability(
                "power.battery.info", "array", scope="device"
            ),
            "audio.prompt.level": PropertyCapability(
                "audio.prompt.level",
                "enum",
                enum_options=(
                    EnumOption("0", "静音"),
                    EnumOption("1", "1"),
                    EnumOption("2", "2"),
                    EnumOption("3", "3"),
                    EnumOption("4", "4"),
                    EnumOption("5", "5"),
                ),
                scope="device",
            ),
            "audio.dnd.ringer": PropertyCapability(
                "audio.dnd.ringer", "int", default_data=0, scope="device"
            ),
            "image.night.enabled": PropertyCapability(
                "image.night.enabled", "int", default_data=0, scope="channel"
            ),
            "detection.motion.distance": PropertyCapability(
                "detection.motion.distance",
                "enum",
                enum_options=(
                    EnumOption("0", "远"),
                    EnumOption("1", "中"),
                    EnumOption("2", "近"),
                ),
                scope="channel",
            ),
        },
        services=frozenset(),
        events=frozenset(),
    )
    configure_imou_ha_device_from_capability(device, detail)
    return device


def test_lock_exposes_new_entities_and_dual_battery() -> None:
    device = _make_lock_device()
    assert PARAM_BATTERY in device.sensors
    assert PARAM_BATTERY_LOCK in device.sensors
    assert PARAM_NIGHT_VISION in device.switches
    assert PARAM_RINGER_DND in device.switches
    assert device.selects[PARAM_PROMPT_VOLUME][PARAM_OPTIONS] == [
        "mute",
        "1",
        "2",
        "3",
        "4",
        "5",
    ]
    assert device.selects[PARAM_MOTION_DISTANCE][PARAM_OPTIONS] == [
        "far",
        "medium",
        "near",
    ]

    manager = ImouHaDeviceManager(MagicMock())
    changed = manager.apply_property_values(
        device,
        {
            "power.battery.info": [
                {"elecPercent": 88, "type": 0, "state": 1, "category": 0},
                {"elecPercent": 64, "type": 1, "state": 1, "category": 0},
            ],
            "audio.prompt.level": "0",
            "detection.motion.distance": "2",
            "audio.dnd.ringer": 1,
            "image.night.enabled": 1,
        },
    )
    assert changed is True
    assert device.sensors[PARAM_BATTERY][PARAM_STATE] == 88
    assert device.sensors[PARAM_BATTERY_LOCK][PARAM_STATE] == 64
    assert device.selects[PARAM_PROMPT_VOLUME][PARAM_CURRENT_OPTION] == "mute"
    assert device.selects[PARAM_MOTION_DISTANCE][PARAM_CURRENT_OPTION] == "near"
    assert device.switches[PARAM_RINGER_DND][PARAM_STATE] is True
    assert device.switches[PARAM_NIGHT_VISION][PARAM_STATE] is True


def test_non_lock_device_does_not_get_battery_lock() -> None:
    cam = ImouHaDevice("CAM1", "Yard", "Imou", "Cell 2", "1.0")
    cam.set_product_id("PID_CAM")
    cam.set_product_device_type("IPC")
    cam.set_channel_id("0")
    cam.set_capability_ids(frozenset({"power.battery.info"}))
    detail = CapabilitySet(
        properties={
            "power.battery.info": PropertyCapability(
                "power.battery.info", "array", scope="device"
            ),
        },
        services=frozenset(),
        events=frozenset(),
    )
    configure_imou_ha_device_from_capability(cam, detail)
    assert PARAM_BATTERY in cam.sensors
    assert PARAM_BATTERY_LOCK not in cam.sensors


def test_power_mode_five_is_long_battery_life_only_on_locks() -> None:
    power_prop = PropertyCapability(
        "power.mode.mode",
        "enum",
        enum_options=(
            EnumOption("0", "自动"),
            EnumOption("3", "正常"),
            EnumOption("5", "高性能"),
        ),
        scope="device",
    )
    detail = CapabilitySet(
        properties={"power.mode.mode": power_prop},
        services=frozenset(),
        events=frozenset(),
    )

    lock = ImouHaDevice("LOCK1", "Door Lock", "Imou", "LC-V8i-Pro", "1.0")
    lock.set_product_device_type("DoorLock")
    lock.set_capability_ids(frozenset({"power.mode.mode"}))
    configure_imou_ha_device_from_capability(lock, detail)
    assert lock.selects["power_mode"][PARAM_OPTIONS] == [
        "auto",
        "normal",
        "long_battery_life",
    ]
    manager = ImouHaDeviceManager(MagicMock())
    manager.apply_property_values(lock, {"power.mode.mode": 5})
    assert lock.selects["power_mode"][PARAM_CURRENT_OPTION] == "long_battery_life"

    cam = ImouHaDevice("CAM1", "Yard", "Imou", "Cell 2", "1.0")
    cam.set_product_device_type("IPC")
    cam.set_capability_ids(frozenset({"power.mode.mode"}))
    configure_imou_ha_device_from_capability(cam, detail)
    assert cam.selects["power_mode"][PARAM_OPTIONS] == [
        "auto",
        "normal",
        "high_performance",
    ]
    manager.apply_property_values(cam, {"power.mode.mode": 5})
    assert cam.selects["power_mode"][PARAM_CURRENT_OPTION] == "high_performance"
