"""Tests for select option friendly-key normalization."""

from __future__ import annotations

import pytest
from pyimouapi2.const import PARAM_DEVICE_VOLUME, PARAM_NIGHT_VISION_MODE
from pyimouapi2.select_option import to_friendly, to_raw


@pytest.mark.parametrize(
    ("select_type", "raw", "friendly"),
    [
        (PARAM_DEVICE_VOLUME, "99", "mute"),
        (PARAM_DEVICE_VOLUME, "-1", "mute"),
        (PARAM_DEVICE_VOLUME, -1, "mute"),
        (PARAM_DEVICE_VOLUME, "0", "low"),
        (PARAM_DEVICE_VOLUME, "1", "medium"),
        (PARAM_DEVICE_VOLUME, "2", "high"),
        (PARAM_NIGHT_VISION_MODE, "0", "intelligent"),
        (PARAM_NIGHT_VISION_MODE, "1", "fullcolor"),
        (PARAM_NIGHT_VISION_MODE, "2", "infrared"),
        (PARAM_NIGHT_VISION_MODE, "3", "off"),
        (PARAM_NIGHT_VISION_MODE, "4", "custom"),
        (PARAM_NIGHT_VISION_MODE, "5", "starlight"),
        (PARAM_NIGHT_VISION_MODE, "intelligent", "intelligent"),
        (PARAM_NIGHT_VISION_MODE, "FullColor", "fullcolor"),
        (PARAM_NIGHT_VISION_MODE, "starlight", "starlight"),
        (PARAM_NIGHT_VISION_MODE, "lowlight", "lowlight"),
        (PARAM_NIGHT_VISION_MODE, "smartlowlight", "smartlowlight"),
    ],
)
def test_to_friendly(select_type: str, raw: str | int, friendly: str) -> None:
    assert to_friendly(select_type, raw) == friendly


@pytest.mark.parametrize(
    ("select_type", "friendly", "raw"),
    [
        (PARAM_DEVICE_VOLUME, "mute", "99"),
        (PARAM_DEVICE_VOLUME, "low", "0"),
        (PARAM_DEVICE_VOLUME, "medium", "1"),
        (PARAM_DEVICE_VOLUME, "high", "2"),
        (PARAM_NIGHT_VISION_MODE, "intelligent", "0"),
        (PARAM_NIGHT_VISION_MODE, "fullcolor", "1"),
        (PARAM_NIGHT_VISION_MODE, "infrared", "2"),
        (PARAM_NIGHT_VISION_MODE, "off", "3"),
        (PARAM_NIGHT_VISION_MODE, "custom", "4"),
        (PARAM_NIGHT_VISION_MODE, "starlight", "5"),
        (PARAM_NIGHT_VISION_MODE, "lowlight", "lowlight"),
        (PARAM_NIGHT_VISION_MODE, "smartlowlight", "smartlowlight"),
    ],
)
def test_to_raw(select_type: str, friendly: str, raw: str) -> None:
    assert to_raw(select_type, friendly) == raw


def test_collection_point_identity() -> None:
    from pyimouapi2.const import PARAM_COLLECTION_POINT

    assert to_friendly(PARAM_COLLECTION_POINT, "door") == "door"
    assert to_raw(PARAM_COLLECTION_POINT, "door") == "door"


@pytest.mark.parametrize(
    ("raw", "friendly"),
    [
        ("0", "auto"),
        ("1", "power_saving"),
        ("2", "super_power_saving"),
        ("3", "normal"),
        ("4", "performance"),
        ("5", "high_performance"),
        ("6", "custom"),
        ("7", "standard"),
        ("8", "continuous_recording"),
        ("9", "vlog"),
        ("10", "aov"),
        ("14", "constant_power"),
    ],
)
def test_power_mode_roundtrip(raw: str, friendly: str) -> None:
    from pyimouapi2.const import PARAM_POWER_MODE

    assert to_friendly(PARAM_POWER_MODE, raw) == friendly
    assert to_raw(PARAM_POWER_MODE, friendly) == raw
