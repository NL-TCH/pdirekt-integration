"""Binaire sensoren voor de P-Direkt integratie."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PDirectCoordinator


def _device_info(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name="P-Direkt",
        manufacturer="P-Direkt",
        model="App-Direkt (onofficieel)",
    )


class PDirectMaintenanceActiveBinarySensor(
    CoordinatorEntity[PDirectCoordinator], BinarySensorEntity
):
    """Geeft aan of P-Direkt actief onderhoud meldt."""

    _attr_has_entity_name = True
    _attr_translation_key = "maintenance_active"
    _attr_icon = "mdi:tools"

    def __init__(
        self, coordinator: PDirectCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_maintenance_active"
        self._attr_device_info = _device_info(entry)

    def _maintenance(self) -> dict[str, Any]:
        data = self.coordinator.data
        if not isinstance(data, dict):
            return {}
        value = data.get("maintenance")
        return value if isinstance(value, dict) else {}

    @property
    def is_on(self) -> bool:
        return bool(self._maintenance().get("actiefOnderhoud"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self._maintenance()
        return {
            "melding": data.get("meldingOnderhoud"),
            "gepland": data.get("actiefGeplandOnderhoud"),
            "melding_gepland": data.get("meldingGeplandOnderhoud"),
        }


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: PDirectCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([PDirectMaintenanceActiveBinarySensor(coordinator, entry)])
