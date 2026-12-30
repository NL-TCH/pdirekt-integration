"""P-Direkt integratie voor Home Assistant (onofficieel)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEY, CONF_PRIVATE_KEY, CONF_SESSION, DOMAIN
from .coordinator import PDirectCoordinator
from .pdirekt_api import PDirectAPI
from .services import async_register_services

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Stel de P-Direkt integratie in vanuit een config entry."""
    api = PDirectAPI(
        api_key=entry.data[CONF_API_KEY],
        private_key=entry.data[CONF_PRIVATE_KEY],
        session=entry.data.get(CONF_SESSION),
    )
    coordinator = PDirectCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_register_services(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Verwijder de integratie uit Home Assistant."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok
