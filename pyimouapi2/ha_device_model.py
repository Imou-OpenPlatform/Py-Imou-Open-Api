from __future__ import annotations

from collections.abc import Set as AbstractSet
from enum import Enum
from math import isfinite
from typing import Any

from .capability.catalog import CapabilitySet
from .const import (
    PARAM_STATE,
    PARAM_STATUS,
    PARAM_TOTAL_BYTES,
    PARAM_USED_BYTES,
)
from .insight.cloud import (
    ai_insight_label_from_status,
    cloud_storage_label_from_cs_status,
)
from .sensor import apply_sensor_state


class DeviceStatus(Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    SLEEP = "sleep"
    UPGRADING = "upgrading"


def _state_values_equal(current: Any, new: Any) -> bool:
    """Compare normalized HA state without treating bool as an integer."""
    if isinstance(current, bool) or isinstance(new, bool):
        return isinstance(current, bool) and isinstance(new, bool) and current is new
    return current == new


def _normalized_battery_level(value: Any) -> int | None:
    """Return one valid integer battery percentage."""
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or (isinstance(value, float) and not isfinite(value))
        or not 0 <= value <= 100
    ):
        return None
    return int(value)


def _battery_level_from_v2_info(
    data: Any, *, target_type: int | None = None
) -> int | None:
    """Select one active battery percentage from power.battery.info.

    When ``target_type`` is set (e.g. ``1`` for door-lock battery), only entries
    matching that ``type`` are considered. Smart locks report ``category=0``
    alongside a valid ``state`` (e.g. ``state=1`` in use), so those entries act
    as a fallback when no ``category=1`` entry is present.
    """
    if not isinstance(data, list):
        return None
    first_active_level: int | None = None
    fallback_type_zero: int | None = None
    fallback_any: int | None = None
    for item in data:
        if not isinstance(item, dict):
            continue
        category = item.get("category")
        battery_type = item.get("type")
        level = _normalized_battery_level(item.get("elecPercent"))
        if level is None:
            continue
        if isinstance(battery_type, bool):
            continue
        if target_type is not None and battery_type != target_type:
            continue
        if category is None:
            # UA7L and similar AOV rows omit category but still report elecPercent.
            if isinstance(battery_type, int):
                if target_type is not None or battery_type == 0:
                    return level
                if first_active_level is None and battery_type >= 0:
                    first_active_level = level
            elif battery_type is None and first_active_level is None:
                first_active_level = level
            continue
        if (
            isinstance(category, bool)
            or not isinstance(category, int)
            or not isinstance(battery_type, int)
            or battery_type < 0
        ):
            continue
        if category == 1:
            if target_type is not None or battery_type == 0:
                return level
            if first_active_level is None:
                first_active_level = level
        elif category == 0:
            state = item.get("state")
            if isinstance(state, int) and not isinstance(state, bool) and state != 6:
                if target_type is not None:
                    if fallback_any is None:
                        fallback_any = level
                elif battery_type == 0 and fallback_type_zero is None:
                    fallback_type_zero = level
                elif fallback_any is None:
                    fallback_any = level
    if first_active_level is not None:
        return first_active_level
    if fallback_type_zero is not None:
        return fallback_type_zero
    return fallback_any


def _byte_count(value: Any) -> int | None:
    """Return a non-negative byte count, or None when the value is not one."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float):
        if not isfinite(value) or value < 0:
            return None
        return int(value)
    if isinstance(value, str):
        try:
            number = float(value)
        except ValueError:
            return None
        if not isfinite(number) or number < 0:
            return None
        return int(number)
    return None


# storageState from storage.local.capacity. 1 is a normal card and 6 is
# "initialization succeeded"; both can carry a size. The other values cannot.
_HEALTHY_STORAGE_STATES = frozenset({"1", "6"})
_STORAGE_STATE_STATUS = {
    "0": "no_card",
    "2": "needs_init",
    "3": "restarting",
    "4": "initializing",
    "5": "init_failed",
    "7": "checking",
    "8": "uninitialized",
}
# storageAbnormal. 1 is also reported for healthy cards and for a missing
# card, so it is not a fault on its own. 4 only means lifetime cannot be read.
_STORAGE_FAULT_STATUS = {
    "2": "worn_out",
    "3": "needs_format",
    "5": "checking",
    "6": "unsupported",
    "7": "mount_failed",
    "8": "read_error",
    "9": "write_error",
    "10": "partition_error",
    "11": "read_only",
}


def _storage_value_from_capacity(raw: Any) -> int | str | None:
    """Return a used percentage, or a status key when no card has a size.

    Several cards on one device are summed when they report a size. A card
    without a size contributes its status instead, and only when no card
    had a size at all.
    """
    rows = raw if isinstance(raw, list) else [raw] if isinstance(raw, dict) else None
    if not rows:
        return None
    total = 0
    used = 0
    status: str | None = None
    for row in rows:
        if not isinstance(row, dict):
            continue
        state = str(row.get("storageState", "")).strip()
        fault = str(row.get("storageAbnormal", "")).strip()
        total_bytes = _byte_count(row.get(PARAM_TOTAL_BYTES))
        used_bytes = _byte_count(row.get(PARAM_USED_BYTES))
        if state in _HEALTHY_STORAGE_STATES and total_bytes and used_bytes is not None:
            total += total_bytes
            used += used_bytes
            continue
        if status is None:
            status = (
                _STORAGE_FAULT_STATUS.get(fault)
                or _STORAGE_STATE_STATUS.get(state)
                or "abnormal"
            )
    if total > 0:
        return int(used * 100 / total)
    return status


class ImouHaDevice:
    def __init__(
        self,
        device_id: str,
        device_name: str,
        manufacturer: str,
        model: str,
        swversion: str,
    ):
        self._device_id = device_id
        self._device_name = device_name
        self._manufacturer = manufacturer
        self._model = model
        self._swversion = swversion
        self._switches: dict[str, dict[str, Any]] = {}
        self._sensors: dict[str, dict[str, Any]] = {}
        apply_sensor_state(self._sensors, PARAM_STATUS, DeviceStatus.OFFLINE.value)
        self._binary_sensors: dict[str, dict[str, Any]] = {}
        self._selects: dict[str, dict[str, Any]] = {}
        self._buttons: dict[str, dict[str, Any]] = {}
        self._texts: dict[str, dict[str, Any]] = {}
        self._alarm_control_panel: dict[str, Any] | None = None
        self._bulb_light: dict[str, Any] | None = None
        self._channel_id: str | None = None
        self._channel_name: str | None = None
        self._is_ipc = False
        self._view_count = 1
        self._product_id: str | None = None
        self._product_device_type: str | None = None
        self._parent_product_id: str | None = None
        self._parent_device_id: str | None = None
        self._access_type = "PaaS"
        self._device_ability = "unknown"
        self._channel_ability = "unknown"
        self._capability_set: CapabilitySet | None = None
        self._capability_ids: frozenset[str] | None = None
        self._device_capability_ids: frozenset[str] = frozenset()
        self._bulb_v2: bool = False
        self._cs_status: str | None = None
        self._ai_insight_status: str | None = None
        self._ai_insight_label: str = "unavailable"
        self._ai_insight_cloud_label: str = "inactive"
        self._play_token_v2: str | None = None
        self._source = ""
        self._property_read_denylist: set[str] = set()

    def _property_read_deny_key(self, scope: str, property_id: str) -> str:
        return f"{scope}:{property_id}"

    def property_read_denied(self, scope: str, property_id: str) -> bool:
        return (
            self._property_read_deny_key(scope, property_id)
            in self._property_read_denylist
        )

    def deny_property_read(self, scope: str, property_id: str) -> None:
        self._property_read_denylist.add(
            self._property_read_deny_key(scope, property_id)
        )

    def clear_property_read_denylist(self) -> None:
        self._property_read_denylist.clear()

    @property
    def device_id(self) -> str:
        return self._device_id

    @property
    def channel_id(self) -> str | None:
        return self._channel_id

    @property
    def channel_name(self) -> str | None:
        return self._channel_name

    @property
    def is_ipc(self) -> bool:
        return self._is_ipc

    @property
    def view_count(self) -> int:
        """Lens count from the device list. Recorders stay at one."""
        return self._view_count

    @property
    def manufacturer(self) -> str:
        return self._manufacturer

    @property
    def model(self) -> str:
        return self._model

    @property
    def swversion(self) -> str:
        return self._swversion

    @property
    def switches(self) -> dict[str, dict[str, Any]]:
        return self._switches

    @property
    def sensors(self) -> dict[str, dict[str, Any]]:
        return self._sensors

    @property
    def binary_sensors(self) -> dict[str, dict[str, Any]]:
        return self._binary_sensors

    @property
    def selects(self) -> dict[str, dict[str, Any]]:
        return self._selects

    @property
    def buttons(self) -> dict[str, dict[str, Any]]:
        return self._buttons

    @property
    def texts(self) -> dict[str, dict[str, Any]]:
        return self._texts

    @property
    def alarm_control_panel(self) -> dict[str, Any] | None:
        return self._alarm_control_panel

    @alarm_control_panel.setter
    def alarm_control_panel(self, value: dict[str, Any] | None) -> None:
        self._alarm_control_panel = value

    @property
    def bulb_light(self) -> dict[str, Any] | None:
        """Color-bulb state, or None when this device is not that bulb."""
        return self._bulb_light

    @bulb_light.setter
    def bulb_light(self, value: dict[str, Any] | None) -> None:
        self._bulb_light = value

    @property
    def product_id(self) -> str | None:
        return self._product_id

    @property
    def product_device_type(self) -> str | None:
        return self._product_device_type

    @property
    def parent_product_id(self) -> str | None:
        return self._parent_product_id

    @property
    def access_type(self) -> str:
        return self._access_type

    @property
    def parent_device_id(self) -> str | None:
        return self._parent_device_id

    @property
    def device_ability(self) -> str:
        return self._device_ability

    @property
    def channel_ability(self) -> str:
        return self._channel_ability

    @property
    def device_name(self) -> str:
        return self._device_name

    def set_product_id(self, product_id: str) -> None:
        self._product_id = product_id

    def set_product_device_type(self, value: str | None) -> None:
        self._product_device_type = value

    def set_parent_product_id(self, parent_product_id: str) -> None:
        self._parent_product_id = parent_product_id

    def set_access_type(self, access_type: str) -> None:
        self._access_type = access_type

    def set_parent_device_id(self, parent_device_id: str) -> None:
        self._parent_device_id = parent_device_id

    def set_device_ability(self, device_ability: str) -> None:
        self._device_ability = device_ability

    @property
    def play_token_v2(self) -> str | None:
        """Encrypted play credential copied from the device list."""
        return self._play_token_v2

    def set_play_token_v2(self, play_token_v2: str | None) -> None:
        self._play_token_v2 = play_token_v2 or None

    @property
    def source(self) -> str:
        """Device detail ``source``, such as ``bind`` or ``share``."""
        return self._source

    def set_source(self, source: str) -> None:
        self._source = source

    def set_channel_ability(self, channel_ability: str) -> None:
        self._channel_ability = channel_ability

    @property
    def cs_status(self) -> str | None:
        """Raw cloud-storage status from the device list."""
        return self._cs_status

    def set_cs_status(self, cs_status: str | None) -> None:
        self._cs_status = cs_status

    @property
    def cloud_storage_label(self) -> str:
        """Cloud storage sensor state derived from ``csStatus``."""
        return cloud_storage_label_from_cs_status(self._cs_status)

    @property
    def ai_insight_status(self) -> str | None:
        """Raw AI Insight status from the device list."""
        return self._ai_insight_status

    def set_ai_insight_status(self, ai_insight_status: str | None) -> None:
        self._ai_insight_status = ai_insight_status
        self._ai_insight_label = ai_insight_label_from_status(ai_insight_status)

    def set_ai_insight_label(self, label: str) -> None:
        if label in ("active", "paused", "inactive", "unavailable"):
            self._ai_insight_label = label

    @property
    def ai_insight_label(self) -> str:
        """AI Insight sensor: device list, refined by queryDeviceAiInsight when open."""
        return self._ai_insight_label

    @property
    def ai_insight_active(self) -> bool:
        """True when the AI Insight plan is in use."""
        return self._ai_insight_label == "active"

    @property
    def ai_insight_usable(self) -> bool:
        """True when the plan is in use or paused (briefing still applies)."""
        return self._ai_insight_label in ("active", "paused")

    @property
    def ai_insight_cloud_label(self) -> str:
        """AI Insight cloud plan from getDeviceCloud when cloud storage is active."""
        return self._ai_insight_cloud_label

    def set_ai_insight_cloud_label(self, label: str) -> None:
        if label in ("active", "paused", "inactive", "unavailable"):
            self._ai_insight_cloud_label = label

    @property
    def ai_insight_cloud_active(self) -> bool:
        return self._ai_insight_cloud_label == "active"

    @property
    def ai_insight_cloud_usable(self) -> bool:
        """True when the cloud plan is in use or paused (briefing still applies)."""
        return self._ai_insight_cloud_label in ("active", "paused")

    @property
    def insight_features_active(self) -> bool:
        """Briefing and search when AI Insight or AI Insight cloud storage applies."""
        return self.ai_insight_usable or self.ai_insight_cloud_usable

    def set_capability_set(self, capability_set: CapabilitySet) -> None:
        self._capability_set = capability_set
        self.clear_property_read_denylist()

    @property
    def capability_set(self) -> CapabilitySet | None:
        return self._capability_set

    @property
    def capability_ids(self) -> frozenset[str] | None:
        return self._capability_ids

    def set_capability_ids(self, capability_ids: AbstractSet[str] | None) -> None:
        if capability_ids is None:
            self._capability_ids = None
            return
        self._capability_ids = frozenset(capability_ids)

    @property
    def device_capability_ids(self) -> frozenset[str]:
        """Capability ids from the parent device, on every channel row."""
        return self._device_capability_ids

    def set_device_capability_ids(self, capability_ids: AbstractSet[str]) -> None:
        self._device_capability_ids = frozenset(capability_ids)

    @property
    def capability_snapshot(
        self,
    ) -> tuple[str | None, frozenset[str] | None, CapabilitySet | None]:
        """Return the product type, page ids, and V2 capabilities for entity setup."""
        return (self._product_device_type, self._capability_ids, self._capability_set)

    def set_bulb_v2(self, enabled: bool = True) -> None:
        self._bulb_v2 = enabled

    @property
    def bulb_v2(self) -> bool:
        return self._bulb_v2

    def apply_identity(self, other: ImouHaDevice) -> None:
        """Copy name, model, and firmware from a freshly listed device."""
        self._device_name = other.device_name
        self._model = other.model
        self._swversion = other.swversion
        if other.channel_name is not None:
            self._channel_name = other.channel_name
        self._cs_status = other.cs_status
        self.set_ai_insight_status(other.ai_insight_status)
        token = other.play_token_v2
        if isinstance(token, str) and token:
            self.set_play_token_v2(token)
        if isinstance(other.source, str) and other.source:
            self._source = other.source
        self._access_type = other.access_type
        self._view_count = other.view_count

    def replace_capabilities(self, other: ImouHaDevice) -> list[str]:
        """Take another's entities, keeping state for keys that still exist.

        Returns entity suffixes that disappeared, so the caller can drop them.
        The online status sensor is never removed.
        """
        removed: list[str] = []
        for attr in (
            "switches",
            "sensors",
            "binary_sensors",
            "selects",
            "buttons",
            "texts",
        ):
            current: dict[str, dict[str, Any]] = getattr(self, attr)
            fresh: dict[str, dict[str, Any]] = getattr(other, attr)
            for key in list(current):
                if key in fresh or (attr == "sensors" and key == PARAM_STATUS):
                    continue
                del current[key]
                removed.append(key)
            for key, value in fresh.items():
                merged = (
                    {**value, PARAM_STATE: current[key][PARAM_STATE]}
                    if key in current and PARAM_STATE in current[key]
                    else value
                )
                current[key] = merged
        if other.bulb_light is None:
            if self._bulb_light is not None:
                removed.append("bulb")
            self._bulb_light = None
        elif self._bulb_light is None:
            self._bulb_light = other.bulb_light
        if other.alarm_control_panel is None:
            if self._alarm_control_panel is not None:
                removed.append("alarm_control_panel")
            self._alarm_control_panel = None
        elif (
            self._alarm_control_panel is not None
            and PARAM_STATE in self._alarm_control_panel
        ):
            self._alarm_control_panel = {
                **other.alarm_control_panel,
                PARAM_STATE: self._alarm_control_panel[PARAM_STATE],
            }
        else:
            self._alarm_control_panel = other.alarm_control_panel
        self._device_ability = other.device_ability
        self._channel_ability = other.channel_ability
        self._is_ipc = other.is_ipc
        self._product_device_type = other.product_device_type
        self._capability_set = other.capability_set
        self._capability_ids = other.capability_ids
        self._device_capability_ids = other.device_capability_ids
        self._bulb_v2 = other.bulb_v2
        self.clear_property_read_denylist()
        return removed

    def __str__(self) -> str:
        return (
            f"device_id: {self._device_id}, product_id:{self._product_id},parent_device_id:{self._parent_device_id},device_name: {self._device_name}, manufacturer: {self._manufacturer}, "
            f"model: {self._model}, swversion: {self._swversion},selects:{self._selects},sensors:{self._sensors},"
            f"switches:{self._switches},binary_sensors:{self.binary_sensors},buttons:{self._buttons},texts:{self.texts}"
        )

    def set_channel_id(self, channel_id: str) -> None:
        self._channel_id = channel_id

    def set_channel_name(self, channel_name: str) -> None:
        self._channel_name = channel_name

    def set_is_ipc(self, is_ipc: bool) -> None:
        self._is_ipc = is_ipc

    def set_view_count(self, view_count: int) -> None:
        self._view_count = (
            view_count
            if isinstance(view_count, int)
            and not isinstance(view_count, bool)
            and view_count > 0
            else 1
        )


def device_is_iot(device: ImouHaDevice) -> bool:
    """A device list row that includes productId is an IoT device."""
    product_id = device.product_id
    return isinstance(product_id, str) and bool(product_id.strip())
