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
SERVICE_UPDATE_MARITAL_STATUS = "update_marital_status"
SERVICE_UPDATE_NAME = "update_name"
SERVICE_UPDATE_IBAN = "update_iban"
SERVICE_DELETE_IBAN = "delete_iban"
SERVICE_UPDATE_PRIVATE_PHONE = "update_private_phone"
SERVICE_UPDATE_BUSINESS_PHONE = "update_business_phone"
SERVICE_UPDATE_HOME_ADDRESS = "update_home_address"
SERVICE_DELETE_HOME_ADDRESS = "delete_home_address"
SERVICE_ADD_EMERGENCY_CONTACT = "add_emergency_contact"
SERVICE_DELETE_EMERGENCY_CONTACT = "delete_emergency_contact"
SERVICE_ADD_POSTAL_ADDRESS = "add_postal_address"
SERVICE_DELETE_POSTAL_ADDRESS = "delete_postal_address"
SERVICE_SUBMIT_WERKGEVERSVERKLARING = "submit_werkgeversverklaring"
SERVICE_SUBMIT_IKB = "submit_ikb"
SERVICE_SAVE_TRAJECT = "save_traject"
SERVICE_SUBMIT_SPECIAL_LEAVE = "submit_special_leave"

SPECIAL_LEAVE_SCENARIOS = ("YOV4", "YZVF", "YAGV", "YRBV", "YZSV", "YBGV", "YASO")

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

UPDATE_MARITAL_STATUS_SCHEMA = vol.Schema(
    {
        vol.Required("code"): cv.string,
        vol.Required("date"): cv.string,
        vol.Optional("entry_id"): cv.string,
    }
)

UPDATE_NAME_SCHEMA = vol.Schema(
    {
        vol.Optional("nickname"): cv.string,
        vol.Optional("prefix2"): cv.string,
        vol.Optional("partnername"): cv.string,
        vol.Optional("title"): cv.string,
        vol.Optional("title2"): cv.string,
        vol.Optional("nameformat"): vol.Coerce(int),
        vol.Optional("entry_id"): cv.string,
    }
)

UPDATE_IBAN_SCHEMA = vol.Schema(
    {
        vol.Required("iban"): cv.string,
        vol.Required("start_date"): cv.string,
        vol.Optional("entry_id"): cv.string,
    }
)

DELETE_IBAN_SCHEMA = vol.Schema(
    {
        vol.Required("start_date"): cv.string,
        vol.Optional("entry_id"): cv.string,
    }
)

UPDATE_PHONE_SCHEMA = vol.Schema(
    {
        vol.Required("phone"): cv.string,
        vol.Optional("entry_id"): cv.string,
    }
)

ADDRESS_FIELDS = {
    vol.Required("start_date"): cv.string,
    vol.Required("postcode"): cv.string,
    vol.Required("house_number"): cv.string,
    vol.Optional("addition", default=""): cv.string,
    vol.Required("street"): cv.string,
    vol.Required("residence"): cv.string,
    vol.Optional("entry_id"): cv.string,
}

UPDATE_HOME_ADDRESS_SCHEMA = vol.Schema(ADDRESS_FIELDS)

DELETE_HOME_ADDRESS_SCHEMA = vol.Schema(
    {
        vol.Required("start_date"): cv.string,
        vol.Optional("entry_id"): cv.string,
    }
)

ADD_EMERGENCY_CONTACT_SCHEMA = vol.Schema(
    {
        vol.Required("contact"): cv.string,
        vol.Required("phone"): cv.string,
        vol.Required("postcode"): cv.string,
        vol.Required("house_number"): cv.string,
        vol.Optional("addition", default=""): cv.string,
        vol.Required("street"): cv.string,
        vol.Required("residence"): cv.string,
        vol.Optional("start_date"): cv.string,
        vol.Optional("end_date"): cv.string,
        vol.Optional("entry_id"): cv.string,
    }
)

DELETE_EMERGENCY_CONTACT_SCHEMA = vol.Schema(
    {
        vol.Required("seqnr"): vol.Coerce(int),
        vol.Required("start_date"): cv.string,
        vol.Required("end_date"): cv.string,
        vol.Optional("entry_id"): cv.string,
    }
)

ADD_POSTAL_ADDRESS_SCHEMA = vol.Schema(ADDRESS_FIELDS)

DELETE_POSTAL_ADDRESS_SCHEMA = vol.Schema(
    {
        vol.Required("start_date"): cv.string,
        vol.Required("end_date"): cv.string,
        vol.Optional("entry_id"): cv.string,
    }
)

SUBMIT_WERKGEVERSVERKLARING_SCHEMA = vol.Schema(
    {
        vol.Optional("comments", default=""): cv.string,
        vol.Optional("additional_needed", default=False): cv.boolean,
        vol.Optional("entry_id"): cv.string,
    }
)

SUBMIT_IKB_SCHEMA = vol.Schema(
    {
        vol.Required("event"): vol.In(("CHECK", "SEND")),
        vol.Optional("special_data", default=None): vol.Any(None, dict),
        vol.Optional("entry_id"): cv.string,
    }
)

SAVE_TRAJECT_SCHEMA = vol.Schema(
    {
        vol.Required("special_data"): dict,
        vol.Optional("entry_id"): cv.string,
    }
)

SUBMIT_SPECIAL_LEAVE_SCHEMA = vol.Schema(
    {
        vol.Required("scenario"): vol.In(SPECIAL_LEAVE_SCENARIOS),
        vol.Required("event"): cv.string,
        vol.Optional("special_data", default=None): vol.Any(None, dict),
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
        if len(text) == 8 and text.isdigit():
            parsed = date(int(text[:4]), int(text[4:6]), int(text[6:8]))
        else:
            parsed = date.fromisoformat(text)
    except ValueError as exc:
        raise HomeAssistantError(
            f"{field} moet een datum zijn als JJJJ-MM-DD of JJJJMMDD"
        ) from exc
    return parsed.isoformat()


def _compact_date(value: Any, field: str) -> str:
    return _iso_date(value, field).replace("-", "")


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


def _clean_postcode(value: Any) -> str:
    return _required_text(value, "postcode").replace(" ", "")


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

    async def _run(coordinator: PDirectCoordinator, target) -> Any:
        try:
            return await hass.async_add_executor_job(target)
        except PDirectApiError as err:
            _LOGGER.warning("P-Direkt API-fout (HTTP %s)", err.status_code)
            raise HomeAssistantError(
                f"P-Direkt API-fout (HTTP {err.status_code}): {str(err)[:300]}"
            ) from err
        except HomeAssistantError:
            raise
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("P-Direkt servicefout: %s", type(err).__name__)
            raise HomeAssistantError(
                f"P-Direkt fout ({type(err).__name__})"
            ) from err

    async def _call(
        coordinator: PDirectCoordinator,
        method: str,
        path: str,
        base: str = "/api/v1",
        data: Any = None,
    ) -> Any:
        return await _run(
            coordinator,
            lambda: coordinator.api.call(method, path, base=base, data=data),
        )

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

    async def _handle_update_marital_status(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        code = _required_text(call.data["code"], "code")
        datum = _compact_date(call.data["date"], "date")

        def _do() -> Any:
            employee = coordinator.api.call("GET", "/employee", base="/api/v1")
            personal = (
                employee.get("personal", {})
                if isinstance(employee, dict)
                else {}
            )
            startdatum = personal.get("startdate") if isinstance(personal, dict) else None
            if not startdatum:
                raise HomeAssistantError(
                    "Geen startdatum gevonden in de personeelskaart"
                )
            return coordinator.api.call(
                "POST",
                "/burgerstaatSubmit",
                base="/api/v1",
                data={
                    "startdatum": str(startdatum),
                    "code": code,
                    "datum_burger_staat": datum,
                },
            )

        result = await _run(coordinator, _do)
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_update_name(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        overrides = {
            key: call.data[key]
            for key in (
                "nickname",
                "prefix2",
                "partnername",
                "title",
                "title2",
                "nameformat",
            )
            if key in call.data and call.data[key] is not None
        }
        if not overrides:
            raise HomeAssistantError("Geef minstens één naamveld op")

        def _do() -> Any:
            employee = coordinator.api.call("GET", "/employee", base="/api/v1")
            personal = (
                employee.get("personal", {})
                if isinstance(employee, dict)
                else {}
            )
            if not isinstance(personal, dict):
                personal = {}
            body = {
                "nickname": str(personal.get("nickname") or ""),
                "prefix2": str(personal.get("prefix2") or ""),
                "partnername": str(personal.get("partnerName") or ""),
                "title": str(personal.get("title") or ""),
                "title2": str(personal.get("title2") or ""),
                "nameformat": int(personal.get("nameCode") or 0),
            }
            for key, value in overrides.items():
                if key == "nameformat":
                    body[key] = int(value)
                else:
                    body[key] = str(value)
            return coordinator.api.call(
                "POST", "/employeeNameSubmit", base="/api/v1", data=body
            )

        result = await _run(coordinator, _do)
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_update_iban(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        iban = _required_text(call.data["iban"], "iban").replace(" ", "").upper()
        start = _compact_date(call.data["start_date"], "start_date")
        result = await _call(
            coordinator,
            "POST",
            "/employeeIbanSubmit",
            data={"iban": iban, "startdate": start},
        )
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_delete_iban(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        start = _iso_date(call.data["start_date"], "start_date")
        result = await _call(
            coordinator,
            "DELETE",
            "/employeeIbanSubmit",
            data={"data": {"startdate": start}},
        )
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_update_private_phone(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        phone = _required_text(call.data["phone"], "phone")
        result = await _call(
            coordinator,
            "POST",
            "/employeePrivatePhoneSubmit",
            data={"phonePrivate": phone},
        )
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_update_business_phone(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        phone = _required_text(call.data["phone"], "phone")
        result = await _call(
            coordinator,
            "POST",
            "/employeeBusinessPhoneSubmit",
            data={"phoneBusiness": phone},
        )
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_update_home_address(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        body = {
            "startdate": _compact_date(call.data["start_date"], "start_date"),
            "postcode": _clean_postcode(call.data["postcode"]),
            "residence": _required_text(call.data["residence"], "residence"),
            "houseNo": _required_text(call.data["house_number"], "house_number"),
            "houseNoAddition": str(call.data.get("addition") or "").strip(),
            "street": _required_text(call.data["street"], "street"),
        }
        result = await _call(
            coordinator, "POST", "/employeeAddressSubmit", data=body
        )
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_delete_home_address(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        start = _iso_date(call.data["start_date"], "start_date")
        result = await _call(
            coordinator,
            "DELETE",
            "/employeeAddressSubmit",
            data={"data": {"startdate": start}},
        )
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_add_emergency_contact(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        start_raw = call.data.get("start_date")
        end_raw = call.data.get("end_date")
        if start_raw:
            start = _iso_date(start_raw, "start_date")
        else:
            start = date.today().isoformat()
        body = {
            "contactpersoon": _required_text(call.data["contact"], "contact"),
            "telefoon": _required_text(call.data["phone"], "phone"),
            "postcode": _clean_postcode(call.data["postcode"]),
            "huisnummer": _required_text(
                call.data["house_number"], "house_number"
            ),
            "toevoeging": str(call.data.get("addition") or "").strip(),
            "straat": _required_text(call.data["street"], "street"),
            "woonplaats": _required_text(call.data["residence"], "residence"),
            "begindatum": start.replace("-", ""),
        }
        if end_raw:
            end = _iso_date(end_raw, "end_date")
            if end < start:
                raise HomeAssistantError(
                    "end_date mag niet voor start_date liggen"
                )
            body["einddatum"] = end.replace("-", "")
        result = await _call(
            coordinator, "POST", "/noodcontactSubmit", data=body
        )
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_delete_emergency_contact(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        seqnr = str(int(call.data["seqnr"]))
        start = _iso_date(call.data["start_date"], "start_date")
        end = _iso_date(call.data["end_date"], "end_date")
        result = await _call(
            coordinator, "POST", f"/noodcontact/{seqnr}/{start}/{end}"
        )
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_add_postal_address(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        start_iso = _iso_date(call.data["start_date"], "start_date")
        body = {
            "postcode": _clean_postcode(call.data["postcode"]),
            "huisnummer": _required_text(
                call.data["house_number"], "house_number"
            ),
            "toevoeging": str(call.data.get("addition") or "").strip(),
            "straat": _required_text(call.data["street"], "street"),
            "woonplaats": _required_text(call.data["residence"], "residence"),
            "ingangsdatum": [start_iso],
            "begindatum": start_iso.replace("-", ""),
        }
        result = await _call(
            coordinator, "POST", "/postadresSubmit", data=body
        )
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_delete_postal_address(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        start = _iso_date(call.data["start_date"], "start_date")
        end = _iso_date(call.data["end_date"], "end_date")
        result = await _call(
            coordinator, "DELETE", f"/postadres/{start}/{end}"
        )
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_submit_werkgeversverklaring(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        body = {
            "scenario": "YWGV",
            "mode": "CREATE",
            "event": "SEND",
            "specialData": {
                "comments": str(call.data.get("comments") or ""),
                "additionalNeeded": bool(call.data.get("additional_needed", False)),
            },
        }
        result = await _call(coordinator, "POST", "/form", data=body)
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_submit_ikb(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        event = str(call.data["event"]).upper()
        body: dict[str, Any] = {"scenario": "IKB", "event": event}
        special_data = call.data.get("special_data")
        if special_data is not None:
            body["specialData"] = special_data
        result = await _call(coordinator, "POST", "/form", data=body)
        if event != "CHECK":
            await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_save_traject(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        special_data = call.data.get("special_data")
        if not isinstance(special_data, dict):
            raise HomeAssistantError("special_data moet een JSON-object zijn")
        body = {
            "scenario": "TRAJECT",
            "event": "SAVE",
            "specialData": special_data,
        }
        result = await _call(coordinator, "POST", "/form", data=body)
        await coordinator.async_request_refresh()
        return {"result": result}

    async def _handle_submit_special_leave(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        scenario = str(call.data["scenario"]).upper()
        if scenario not in SPECIAL_LEAVE_SCENARIOS:
            raise HomeAssistantError(
                "scenario moet een van deze zijn: " + ", ".join(SPECIAL_LEAVE_SCENARIOS)
            )
        event = str(call.data["event"]).upper()
        body: dict[str, Any] = {"scenario": scenario, "event": event}
        special_data = call.data.get("special_data")
        if special_data is not None:
            body["specialData"] = special_data
        result = await _call(coordinator, "POST", "/form", data=body)
        await coordinator.async_request_refresh()
        return {"result": result}

    services = (
        (SERVICE_CALL_API, _handle_call_api, CALL_API_SCHEMA),
        (SERVICE_SUBMIT_FORM, _handle_submit_form, SUBMIT_FORM_SCHEMA),
        (SERVICE_REGISTER_LEAVE, _handle_register_leave, REGISTER_LEAVE_SCHEMA),
        (SERVICE_CHANGE_LEAVE, _handle_change_leave, CHANGE_LEAVE_SCHEMA),
        (SERVICE_DELETE_LEAVE, _handle_delete_leave, DELETE_LEAVE_SCHEMA),
        (
            SERVICE_UPDATE_MARITAL_STATUS,
            _handle_update_marital_status,
            UPDATE_MARITAL_STATUS_SCHEMA,
        ),
        (SERVICE_UPDATE_NAME, _handle_update_name, UPDATE_NAME_SCHEMA),
        (SERVICE_UPDATE_IBAN, _handle_update_iban, UPDATE_IBAN_SCHEMA),
        (SERVICE_DELETE_IBAN, _handle_delete_iban, DELETE_IBAN_SCHEMA),
        (
            SERVICE_UPDATE_PRIVATE_PHONE,
            _handle_update_private_phone,
            UPDATE_PHONE_SCHEMA,
        ),
        (
            SERVICE_UPDATE_BUSINESS_PHONE,
            _handle_update_business_phone,
            UPDATE_PHONE_SCHEMA,
        ),
        (
            SERVICE_UPDATE_HOME_ADDRESS,
            _handle_update_home_address,
            UPDATE_HOME_ADDRESS_SCHEMA,
        ),
        (
            SERVICE_DELETE_HOME_ADDRESS,
            _handle_delete_home_address,
            DELETE_HOME_ADDRESS_SCHEMA,
        ),
        (
            SERVICE_ADD_EMERGENCY_CONTACT,
            _handle_add_emergency_contact,
            ADD_EMERGENCY_CONTACT_SCHEMA,
        ),
        (
            SERVICE_DELETE_EMERGENCY_CONTACT,
            _handle_delete_emergency_contact,
            DELETE_EMERGENCY_CONTACT_SCHEMA,
        ),
        (
            SERVICE_ADD_POSTAL_ADDRESS,
            _handle_add_postal_address,
            ADD_POSTAL_ADDRESS_SCHEMA,
        ),
        (
            SERVICE_DELETE_POSTAL_ADDRESS,
            _handle_delete_postal_address,
            DELETE_POSTAL_ADDRESS_SCHEMA,
        ),
        (
            SERVICE_SUBMIT_WERKGEVERSVERKLARING,
            _handle_submit_werkgeversverklaring,
            SUBMIT_WERKGEVERSVERKLARING_SCHEMA,
        ),
        (SERVICE_SUBMIT_IKB, _handle_submit_ikb, SUBMIT_IKB_SCHEMA),
        (SERVICE_SAVE_TRAJECT, _handle_save_traject, SAVE_TRAJECT_SCHEMA),
        (
            SERVICE_SUBMIT_SPECIAL_LEAVE,
            _handle_submit_special_leave,
            SUBMIT_SPECIAL_LEAVE_SCHEMA,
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
