"""DataUpdateCoordinator voor de P-Direkt integratie."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DEFAULT_UPDATE_INTERVAL_MINUTES, DOMAIN
from .pdirekt_api import PDirectAPI, PDirectApiError

_LOGGER = logging.getLogger(__name__)


def _is_auth_error(err: PDirectApiError) -> bool:
    """Bepaal of een API-fout waarschijnlijk door een verlopen sessie komt."""
    if err.status_code in (401, 403):
        return True
    if err.status_code == 400:
        text = str(err).lower()
        return any(
            word in text
            for word in (
                "session",
                "sessie",
                "logon",
                "login",
                "unauthor",
                "niet geautoriseerd",
                "token",
            )
        )
    return False


class PDirectCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Haalt periodiek de read-only P-Direkt-gegevens op."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: PDirectAPI) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(minutes=DEFAULT_UPDATE_INTERVAL_MINUTES),
        )
        self.api = api
        self.entry = entry

    def _fetch_sync(self) -> dict[str, Any]:
        api = self.api
        return {
            "leave_total": api.call("GET", "/leaveBalanceTotal", base="/api/v1"),
            "next_pay": api.call("GET", "/nextPay", base="/api/v1"),
            "next_leave": api.call("GET", "/nextLeave", base="/api/v1"),
            "bevallingsverlof": api.call("GET", "/bevallingsverlof", base="/api/v1"),
            "maintenance": api.call("GET", "/status/status", base="/api_maint/v1"),
        }

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.hass.async_add_executor_job(self._fetch_sync)
        except PDirectApiError as err:
            if _is_auth_error(err):
                # Start ook zelf de reauth-flow: niet elke HA-versie doet dat
                # automatisch vanuit de coordinator.
                self.entry.async_start_reauth(self.hass)
                raise ConfigEntryAuthFailed(
                    "P-Direkt sessie verlopen; log opnieuw in met je PIN."
                ) from err
            _LOGGER.warning(
                "P-Direkt API-fout (HTTP %s); nieuwe poging volgt", err.status_code
            )
            raise UpdateFailed(f"P-Direkt API-fout (HTTP {err.status_code})") from err
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "P-Direkt niet bereikbaar (%s); nieuwe poging volgt",
                type(err).__name__,
            )
            raise UpdateFailed(
                f"P-Direkt niet bereikbaar ({type(err).__name__})"
            ) from err
