"""Services voor schrijfacties (POST/PUT/PATCH/DELETE) in de P-Direkt integratie."""

from __future__ import annotations

import logging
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
    """Registreer de schrijf-services (eenmalig per Home Assistant)."""

    async def _handle_call_api(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        method = str(call.data["method"]).upper()
        base = str(call.data.get("base", "/api/v1"))
        path = str(call.data["path"])
        data = call.data.get("data")
        if not path.startswith("/") or ".." in path:
            raise HomeAssistantError("path moet met '/' beginnen en mag geen '..' bevatten")
        try:
            result = await hass.async_add_executor_job(
                lambda: coordinator.api.call(method, path, base=base, data=data)
            )
        except PDirectApiError as err:
            _LOGGER.warning("P-Direkt call_api mislukt (HTTP %s)", err.status_code)
            raise HomeAssistantError(
                f"P-Direkt API-fout (HTTP {err.status_code}): {str(err)[:300]}"
            ) from err
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("P-Direkt call_api fout: %s", type(err).__name__)
            raise HomeAssistantError(
                f"P-Direkt fout ({type(err).__name__})"
            ) from err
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
        try:
            result = await hass.async_add_executor_job(
                lambda: coordinator.api.call(
                    "POST", "/form", base="/api/v1", data=body
                )
            )
        except PDirectApiError as err:
            _LOGGER.warning("P-Direkt submit_form mislukt (HTTP %s)", err.status_code)
            raise HomeAssistantError(
                f"P-Direkt API-fout (HTTP {err.status_code}): {str(err)[:300]}"
            ) from err
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("P-Direkt submit_form fout: %s", type(err).__name__)
            raise HomeAssistantError(
                f"P-Direkt fout ({type(err).__name__})"
            ) from err
        await coordinator.async_request_refresh()
        return {"result": result}

    if not hass.services.has_service(DOMAIN, SERVICE_CALL_API):
        hass.services.async_register(
            DOMAIN,
            SERVICE_CALL_API,
            _handle_call_api,
            schema=CALL_API_SCHEMA,
            supports_response=SupportsResponse.OPTIONAL,
        )
    if not hass.services.has_service(DOMAIN, SERVICE_SUBMIT_FORM):
        hass.services.async_register(
            DOMAIN,
            SERVICE_SUBMIT_FORM,
            _handle_submit_form,
            schema=SUBMIT_FORM_SCHEMA,
            supports_response=SupportsResponse.OPTIONAL,
        )
