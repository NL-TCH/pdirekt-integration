"""Services voor schrijfacties (POST/PUT/PATCH/DELETE) in de P-Direkt integratie."""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN
from .coordinator import PDirectCoordinator
from .pdirekt_api import PDirectApiError

_LOGGER = logging.getLogger(__name__)

SERVICE_CALL_API = "call_api"
SERVICE_SUBMIT_FORM = "submit_form"
SERVICE_REGISTER_LEAVE = "register_leave"
SERVICE_CHANGE_LEAVE = "change_leave"
SERVICE_DELETE_LEAVE = "delete_leave"

ALLOWED_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
ALLOWED_BASES = ("/api/v1", "/salary/v1", "/api_maint/v1", "/api_reg/v1", "/upload/v1")

CALL_API_SCHEMA = vol.Schema(
    {
        vol.Required("method"): vol.In(ALLOWED_METHODS),
        vol.Optional("base", default="/api/v1"): vol.In(ALLOWED_BASES),
        vol.Required("path"): cv.string,
        vol.Optional("data", default=None): vol.Any(None, dict),
        vol.Optional("entry_id"): cv.string,
    }
)

SUBMIT_FORM_SCHEMA = vol.Schema(
    {
        vol.Required("scenario"): cv.string,
        vol.Required("event"): cv.string,
        vol.Optional("special_data", default=None): vol.Any(None, dict),
        vol.Optional("entry_id"): cv.string,
    }
)

REGISTER_LEAVE_SCHEMA = vol.Schema(
    {
        vol.Required("start_date"): cv.string,
        vol.Required("end_date"): cv.string,
        vol.Required("absence_type"): cv.string,
        vol.Required("hours"): vol.Coerce(float),
        vol.Optional("check_only", default=False): cv.boolean,
        vol.Optional("entry_id"): cv.string,
    }
)

CHANGE_LEAVE_SCHEMA = vol.Schema(
    {
        vol.Required("old_start_date"): cv.string,
        vol.Required("old_end_date"): cv.string,
        vol.Required("old_absence_type"): cv.string,
        vol.Required("old_hours"): vol.Coerce(float),
        vol.Required("new_start_date"): cv.string,
        vol.Required("new_end_date"): cv.string,
        vol.Required("new_absence_type"): cv.string,
        vol.Required("new_hours"): vol.Coerce(float),
        vol.Optional("check_only", default=False): cv.boolean,
        vol.Optional("entry_id"): cv.string,
    }
)

DELETE_LEAVE_SCHEMA = vol.Schema(
    {
        vol.Required("request_id"): cv.string,
        vol.Optional("status", default="POSTED"): cv.string,
        vol.Optional("entry_id"): cv.string,
    }
)


def _iso_date(value: Any, field: str) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    try:
        parsed = date.fromisoformat(text)
    except ValueError as exc:
        raise HomeAssistantError(
            f"{field} moet een datum zijn als JJJJ-MM-DD"
        ) from exc
    return parsed.isoformat()


def _hours(value: Any, field: str = "hours", allow_zero: bool = False) -> float:
    try:
        hours = float(value)
    except (TypeError, ValueError) as exc:
        raise HomeAssistantError(f"{field} moet een getal zijn") from exc
    if hours < 0 or (hours == 0 and not allow_zero):
        raise HomeAssistantError(f"{field} moet groter dan 0 zijn")
    return hours


def _required_text(value: Any, field: str) -> str:
    text = str(value).strip()
    if not text:
        raise HomeAssistantError(f"{field} is verplicht")
    return text


def _safe_path_part(value: Any, field: str) -> str:
    text = str(value).strip()
    if (
        not text
        or "/" in text
        or "\\" in text
        or ".." in text
        or any(char.isspace() for char in text)
    ):
        raise HomeAssistantError(f"{field} bevat ongeldige tekens")
    return text


def _get_coordinator(hass: HomeAssistant, entry_id: str | None) -> PDirectCoordinator:
    coordinators: dict[str, PDirectCoordinator] = hass.data.get(DOMAIN, {})
    if entry_id:
        coordinator = coordinators.get(entry_id)
        if coordinator is None:
            raise HomeAssistantError(f"Onbekende P-Direkt entry_id: {entry_id}")
        return coordinator
    if not coordinators:
        raise HomeAssistantError("De P-Direkt integratie is niet ingesteld.")
    if len(coordinators) > 1:
        raise HomeAssistantError(
            "Er zijn meerdere P-Direkt-configuraties; geef entry_id mee."
        )
    return next(iter(coordinators.values()))


async def async_register_services(hass: HomeAssistant) -> None:
    """Registreer de services (eenmalig per Home Assistant)."""

    async def _call(
        coordinator: PDirectCoordinator,
        method: str,
        path: str,
        base: str = "/api/v1",
        data: Any = None,
    ) -> Any:
        try:
            return await hass.async_add_executor_job(
                lambda: coordinator.api.call(method, path, base=base, data=data)
            )
        except PDirectApiError as err:
            _LOGGER.warning(
                "P-Direkt %s %s mislukt (HTTP %s)", method, path, err.status_code
            )
            raise HomeAssistantError(
                f"P-Direkt API-fout (HTTP {err.status_code}): {str(err)[:300]}"
            ) from err
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "P-Direkt %s %s fout: %s", method, path, type(err).__name__
            )
            raise HomeAssistantError(
                f"P-Direkt fout ({type(err).__name__})"
            ) from err

    async def _handle_call_api(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        method = str(call.data["method"]).upper()
        base = str(call.data.get("base", "/api/v1"))
        path = str(call.data["path"])
        data = call.data.get("data")
        if not path.startswith("/") or ".." in path:
            raise HomeAssistantError("path moet met '/' beginnen en mag geen '..' bevatten")
        result = await _call(coordinator, method, path, base=base, data=data)
        if method != "GET":
            await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_submit_form(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        scenario = str(call.data["scenario"]).upper()
        event = str(call.data["event"]).upper()
        special_data = call.data.get("special_data")
        body: dict[str, Any] = {"scenario": scenario, "event": event}
        if special_data is not None:
            body["specialData"] = special_data
        result = await _call(coordinator, "POST", "/form", data=body)
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_register_leave(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        start = _iso_date(call.data["start_date"], "start_date")
        end = _iso_date(call.data["end_date"], "end_date")
        if end < start:
            raise HomeAssistantError("end_date mag niet voor start_date liggen")
        check_only = bool(call.data.get("check_only", False))
        body = {
            "startDate": start,
            "endDate": end,
            "absenceType": _required_text(
                call.data["absence_type"], "absence_type"
            ),
            "hours": _hours(call.data["hours"]),
            "checkOnly": check_only,
        }
        result = await _call(coordinator, "POST", "/leave", data=body)
        if not check_only:
            await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_change_leave(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        old_start = _iso_date(call.data["old_start_date"], "old_start_date")
        old_end = _iso_date(call.data["old_end_date"], "old_end_date")
        new_start = _iso_date(call.data["new_start_date"], "new_start_date")
        new_end = _iso_date(call.data["new_end_date"], "new_end_date")
        if old_end < old_start:
            raise HomeAssistantError(
                "old_end_date mag niet voor old_start_date liggen"
            )
        if new_end < new_start:
            raise HomeAssistantError(
                "new_end_date mag niet voor new_start_date liggen"
            )
        check_only = bool(call.data.get("check_only", False))
        body = {
            "startDateOld": old_start,
            "endDateOld": old_end,
            "absenceTypeOld": _required_text(
                call.data["old_absence_type"], "old_absence_type"
            ),
            "hoursOld": _hours(
                call.data["old_hours"], "old_hours", allow_zero=True
            ),
            "startDate": new_start,
            "endDate": new_end,
            "absenceType": _required_text(
                call.data["new_absence_type"], "new_absence_type"
            ),
            "hours": _hours(call.data["new_hours"], "new_hours"),
            "checkOnly": check_only,
        }
        result = await _call(coordinator, "POST", "/leaveChange", data=body)
        if not check_only:
            await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_delete_leave(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        request_id = _safe_path_part(call.data["request_id"], "request_id")
        status = _safe_path_part(call.data.get("status", "POSTED"), "status")
        result = await _call(
            coordinator, "POST", f"/leaveDelete/{request_id}/{status}"
        )
        await coordinator.async_request_refresh()
        return {"result": result}

    services = (
        (
            SERVICE_CALL_API,
            _handle_call_api,
            CALL_API_SCHEMA,
        ),
        (
            SERVICE_SUBMIT_FORM,
            _handle_submit_form,
            SUBMIT_FORM_SCHEMA,
        ),
        (
            SERVICE_REGISTER_LEAVE,
            _handle_register_leave,
            REGISTER_LEAVE_SCHEMA,
        ),
        (
            SERVICE_CHANGE_LEAVE,
            _handle_change_leave,
            CHANGE_LEAVE_SCHEMA,
        ),
        (
            SERVICE_DELETE_LEAVE,
            _handle_delete_leave,
            DELETE_LEAVE_SCHEMA,
        ),
    )
    for name, handler, schema in services:
        if not hass.services.has_service(DOMAIN, name):
            hass.services.async_register(
                DOMAIN,
                name,
                handler,
                schema=schema,
                supports_response=SupportsResponse.OPTIONAL,
            )
