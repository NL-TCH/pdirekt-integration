"""DataUpdateCoordinator voor de P-Direkt integratie."""

from __future__ import annotations

import ast
import logging
from datetime import date, timedelta
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_PIN, CONF_SESSION, DEFAULT_UPDATE_INTERVAL_MINUTES, DOMAIN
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


def _api_error_detail(err: Exception) -> str:
    """Haal een leesbare foutmelding uit een PDirectApiError."""
    text = str(err)
    if ": " in text:
        candidate = text.split(": ", 1)[1].strip()
        try:
            parsed = ast.literal_eval(candidate)
        except (ValueError, SyntaxError):
            parsed = None
        if isinstance(parsed, dict):
            for key in ("messageDecrypted", "message", "error"):
                value = parsed.get(key)
                if value:
                    return str(value)
    return text[:300]


def _clean_maintenance_text(value: Any) -> str:
    text = str(value or "").replace("^P", "\n\n").replace("^V", " ").strip()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)


class PDirectMaintenanceError(Exception):
    """P-Direkt is in onderhoud; bevat de officiële onderhoudsmelding."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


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
        self._notification_id = f"pdirekt_problem_{entry.entry_id}"

    def _notify_user(self, message: str) -> None:
        persistent_notification.async_create(
            self.hass,
            message,
            title="P-Direkt niet beschikbaar",
            notification_id=self._notification_id,
        )

    def _clear_notification(self) -> None:
        persistent_notification.async_dismiss(self.hass, self._notification_id)

    def _maintenance_info(self) -> tuple[str, str]:
        """Vraag de onderhoudsstatus op als de gewone API-call faalt.

        Deze methode draait in de executor (via _fetch_sync), niet op de
        Home Assistant-eventloop.
        """
        try:
            data = self.api.call("GET", "/status/status", base="/api_maint/v1")
        except Exception:  # noqa: BLE001
            return "", ""
        if not isinstance(data, dict):
            return "", ""
        if data.get("actiefOnderhoud"):
            return "actief", _clean_maintenance_text(
                data.get("meldingOnderhoud") or data.get("meldingGeplandOnderhoud")
            )
        if data.get("actiefGeplandOnderhoud"):
            return "gepland", _clean_maintenance_text(
                data.get("meldingGeplandOnderhoud") or data.get("meldingOnderhoud")
            )
        return "", ""

    def _optional_call(
        self,
        method: str,
        path: str,
        base: str = "/api/v1",
        data: Any = None,
    ) -> Any:
        """Call een extra endpoint; fouten mogen de kern-sensoren niet breken."""
        try:
            return self.api.call(method, path, base=base, data=data)
        except PDirectApiError as err:
            if _is_auth_error(err):
                raise
            _LOGGER.warning(
                "P-Direkt extra endpoint %s mislukt (HTTP %s)", path, err.status_code
            )
            return None
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "P-Direkt extra endpoint %s fout (%s)", path, type(err).__name__
            )
            return None

    def _fetch_sync(self) -> dict[str, Any]:
        api = self.api
        try:
            data = {
                "leave_total": api.call("GET", "/leaveBalanceTotal", base="/api/v1"),
                "next_pay": api.call("GET", "/nextPay", base="/api/v1"),
                "next_leave": api.call("GET", "/nextLeave", base="/api/v1"),
                "bevallingsverlof": api.call("GET", "/bevallingsverlof", base="/api/v1"),
                "maintenance": api.call("GET", "/status/status", base="/api_maint/v1"),
            }
        except PDirectApiError as err:
            if _is_auth_error(err):
                raise
            kind, maintenance_message = self._maintenance_info()
            if kind:
                raise PDirectMaintenanceError(kind, maintenance_message) from err
            raise

        today = date.today().isoformat()
        data["leave_requests"] = self._optional_call("GET", "/leave") or []
        data["leave_balance"] = self._optional_call("GET", "/leaveBalance") or []
        data["leave_types"] = (
            self._optional_call("GET", f"/leaveTypes/{today}") or []
        )
        data["salary_overview"] = (
            self._optional_call("GET", "/overview", base="/salary/v1") or {}
        )
        data["ikb_init"] = (
            self._optional_call(
                "POST",
                "/form",
                data={"scenario": "IKB", "event": "INIT"},
            )
            or {}
        )
        data["special_leave"] = (
            self._optional_call("GET", "/specialLeave") or []
        )
        return data

    def _login_sync(self, pin: str) -> str:
        """Log opnieuw in met de opgeslagen PIN (draait in de executor)."""
        self.api.login_pin(pin)
        if not self.api.session_token:
            raise RuntimeError("Geen sessietoken ontvangen")
        return self.api.session_token

    def _forget_stored_pin(self) -> None:
        """Verwijder de PIN na een mislukte poging om herhaald proberen te voorkomen."""
        if CONF_PIN not in self.entry.data:
            return
        self.hass.config_entries.async_update_entry(
            self.entry,
            data={
                key: value
                for key, value in self.entry.data.items()
                if key != CONF_PIN
            },
        )

    async def _async_fetch_with_relogin(self) -> dict[str, Any]:
        """Haal data op; bij een verlopen sessie automatisch inloggen met PIN."""
        try:
            return await self.hass.async_add_executor_job(self._fetch_sync)
        except PDirectApiError as err:
            if not _is_auth_error(err):
                raise
            pin = self.entry.data.get(CONF_PIN)
            if not pin:
                raise

            try:
                session = await self.hass.async_add_executor_job(
                    self._login_sync, pin
                )
            except PDirectApiError as login_err:
                _LOGGER.warning(
                    "P-Direkt automatisch inloggen mislukt (HTTP %s)",
                    login_err.status_code,
                )
                if login_err.status_code in (400, 401, 403):
                    # PIN ongeldig of geblokkeerd: niet elke update opnieuw
                    # proberen (voorkomt PIN-lockout) en vraag om nieuwe PIN.
                    self._forget_stored_pin()
                    self._clear_notification()
                    self.entry.async_start_reauth(self.hass)
                    raise ConfigEntryAuthFailed(
                        "P-Direkt sessie verlopen en automatisch inloggen met "
                        "de opgeslagen PIN mislukt; log opnieuw in met je PIN."
                    ) from login_err
                raise

            _LOGGER.info(
                "P-Direkt sessie verlopen; automatisch opnieuw ingelogd met "
                "de opgeslagen PIN."
            )
            self.hass.config_entries.async_update_entry(
                self.entry,
                data={**self.entry.data, CONF_SESSION: session},
            )
            return await self.hass.async_add_executor_job(self._fetch_sync)

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            data = await self._async_fetch_with_relogin()
        except ConfigEntryAuthFailed:
            raise
        except PDirectMaintenanceError as err:
            prefix = (
                "P-Direkt is tijdelijk niet beschikbaar wegens onderhoud."
                if err.kind == "actief"
                else "P-Direkt meldt gepland onderhoud."
            )
            detail = f"{prefix}\n{err.message}" if err.message else prefix
            self._notify_user(detail)
            _LOGGER.warning("%s; nieuwe poging volgt", detail.replace("\n", " "))
            raise UpdateFailed(detail) from err
        except PDirectApiError as err:
            if _is_auth_error(err):
                # Start ook zelf de reauth-flow: niet elke HA-versie doet dat
                # automatisch vanuit de coordinator.
                self._clear_notification()
                self.entry.async_start_reauth(self.hass)
                raise ConfigEntryAuthFailed(
                    "P-Direkt sessie verlopen; log opnieuw in met je PIN."
                ) from err

            detail = _api_error_detail(err)
            message = f"P-Direkt API-fout (HTTP {err.status_code}): {detail}"
            self._notify_user(message)
            _LOGGER.warning("%s; nieuwe poging volgt", message)
            raise UpdateFailed(message) from err
        except Exception as err:  # noqa: BLE001
            message = f"P-Direkt niet bereikbaar ({type(err).__name__}): {str(err)[:200]}"
            self._notify_user(message)
            _LOGGER.warning("%s; nieuwe poging volgt", message)
            raise UpdateFailed(message) from err

        self._clear_notification()
        return data
