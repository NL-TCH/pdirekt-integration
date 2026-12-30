"""Sensoren voor de P-Direkt integratie."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PDirectCoordinator

SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="leave_hours",
        translation_key="leave_hours",
        icon="mdi:beach",
        native_unit_of_measurement="uur",
        suggested_display_precision=2,
    ),
    SensorEntityDescription(
        key="leave_weeks",
        translation_key="leave_weeks",
        icon="mdi:calendar-week",
        native_unit_of_measurement="weken",
        suggested_display_precision=2,
    ),
    SensorEntityDescription(
        key="next_pay_days",
        translation_key="next_pay_days",
        icon="mdi:cash",
        native_unit_of_measurement="dagen",
    ),
    SensorEntityDescription(
        key="next_leave_days",
        translation_key="next_leave_days",
        icon="mdi:airplane-takeoff",
        native_unit_of_measurement="dagen",
    ),
    SensorEntityDescription(
        key="bevallingsverlof_days",
        translation_key="bevallingsverlof_days",
        icon="mdi:baby-carriage",
        native_unit_of_measurement="dagen",
    ),
)


def _section(data: Any, name: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {}
    value = data.get(name)
    return value if isinstance(value, dict) else {}


def _int_or_none(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _extract(key: str, data: Any) -> Any:
    if key == "leave_hours":
        value = _section(data, "leave_total").get("hours")
        return None if value is None else round(float(value), 2)
    if key == "leave_weeks":
        value = _section(data, "leave_total").get("weeks")
        return None if value is None else round(float(value), 2)
    if key == "next_pay_days":
        return _int_or_none(_section(data, "next_pay").get("dagen"))
    if key == "next_leave_days":
        return _int_or_none(_section(data, "next_leave").get("days"))
    if key == "bevallingsverlof_days":
        return _int_or_none(_section(data, "bevallingsverlof").get("dagen"))
    return None


def _device_info(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name="P-Direkt",
        manufacturer="P-Direkt",
        model="App-Direkt (onofficieel)",
    )


class PDirectSensor(CoordinatorEntity[PDirectCoordinator], SensorEntity):
    """Eén P-Direkt sensor."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: PDirectCoordinator,
        entry: ConfigEntry,
        description: SensorEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = _device_info(entry)

    @property
    def native_value(self) -> Any:
        return _extract(self.entity_description.key, self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if self.entity_description.key == "next_leave_days":
            next_leave = _section(self.coordinator.data, "next_leave")
            return {
                "future_leave": next_leave.get("futureLeave"),
                "image": next_leave.get("image"),
            }
        return {}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: PDirectCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        PDirectSensor(coordinator, entry, description) for description in SENSORS
    )
