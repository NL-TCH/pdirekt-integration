"""Config flow voor de P-Direkt integratie."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    CONF_API_KEY,
    CONF_METHOD,
    CONF_PIN,
    CONF_PIN_CONFIRM,
    CONF_PRIVATE_KEY,
    CONF_QR,
    CONF_SESSION,
    DOMAIN,
    METHOD_EXISTING,
    METHOD_QR,
)
from .pdirekt_api import PDirectAPI, PDirectApiError

_LOGGER = logging.getLogger(__name__)


def _valid_pin(pin: str) -> bool:
    return len(pin) == 5 and pin.isdigit()


class PDirectConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow: QR-activatie of bestaande creds.json."""

    VERSION = 1

    def __init__(self) -> None:
        self._api_key: str | None = None
        self._private_key: str | None = None
        self._entry: ConfigEntry | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Kies hoe de integratie wordt ingesteld."""
        if user_input is not None:
            if user_input.get(CONF_METHOD) == METHOD_EXISTING:
                return await self.async_step_existing()
            return await self.async_step_qr()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_METHOD, default=METHOD_QR): vol.In(
                        {
                            METHOD_QR: "Nieuwe QR-activatie",
                            METHOD_EXISTING: "Bestaande creds.json (geavanceerd)",
                        }
                    ),
                }
            ),
        )

    async def async_step_qr(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Activeer een nieuw device met de QR-string."""
        errors: dict[str, str] = {}
        if user_input is not None:
            qr = str(user_input.get(CONF_QR, "")).strip()
            try:
                api = PDirectAPI()
                await self.hass.async_add_executor_job(api.activate_qr, qr)
            except ValueError:
                errors[CONF_QR] = "invalid_qr"
            except PDirectApiError as err:
                _LOGGER.warning(
                    "P-Direkt QR-activatie mislukt (HTTP %s)", err.status_code
                )
                errors["base"] = "activation_failed"
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning(
                    "P-Direkt QR-activatie fout: %s", type(err).__name__
                )
                errors["base"] = "cannot_connect"
            else:
                self._api_key = api.api_key
                self._private_key = api.private_key
                return await self.async_step_pin()
        return self.async_show_form(
            step_id="qr",
            data_schema=vol.Schema({vol.Required(CONF_QR): str}),
            errors=errors,
        )

    @staticmethod
    def _set_pin_and_login(api: PDirectAPI, pin: str) -> str:
        """Zet de PIN (als dat nog moet) en log in; geeft sessietoken terug."""
        try:
            api.set_pin(pin)
        except Exception:  # noqa: BLE001
            # Als de PIN al gezet is (bijv. na een eerdere mislukte poging),
            # beslist login_pin hieronder of de PIN klopt.
            pass
        api.login_pin(pin)
        if not api.session_token:
            raise RuntimeError("Geen sessietoken ontvangen")
        return api.session_token

    async def async_step_pin(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Vraag de PIN en rond de activatie af."""
        errors: dict[str, str] = {}
        if not self._api_key or not self._private_key:
            return await self.async_step_qr()
        if user_input is not None:
            pin = str(user_input.get(CONF_PIN, "")).strip()
            confirm = str(user_input.get(CONF_PIN_CONFIRM, "")).strip()
            if not _valid_pin(pin):
                errors[CONF_PIN] = "invalid_pin"
            elif pin != confirm:
                errors[CONF_PIN_CONFIRM] = "pin_mismatch"
            else:
                try:
                    api = PDirectAPI(
                        api_key=self._api_key, private_key=self._private_key
                    )
                    session = await self.hass.async_add_executor_job(
                        self._set_pin_and_login, api, pin
                    )
                except PDirectApiError as err:
                    _LOGGER.warning(
                        "P-Direkt PIN/login mislukt (HTTP %s)", err.status_code
                    )
                    errors["base"] = "pin_failed"
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning(
                        "P-Direkt PIN/login fout: %s", type(err).__name__
                    )
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_create_entry(
                        title="P-Direkt",
                        data={
                            CONF_API_KEY: self._api_key,
                            CONF_PRIVATE_KEY: self._private_key,
                            CONF_SESSION: session,
                            CONF_PIN: pin,
                        },
                    )
        return self.async_show_form(
            step_id="pin",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PIN): str,
                    vol.Required(CONF_PIN_CONFIRM): str,
                }
            ),
            errors=errors,
        )

    @staticmethod
    def _validate_existing(
        api_key: str,
        private_key: str,
        session: str | None,
        pin: str | None,
    ) -> tuple[str, str, str]:
        api = PDirectAPI(
            api_key=api_key, private_key=private_key, session=session
        )
        if not api.session_token:
            if not pin:
                raise ValueError("Geen sessie en geen PIN opgegeven")
            api.login_pin(pin)
        else:
            try:
                api.call("GET", "/leaveBalanceTotal")
            except PDirectApiError as err:
                if pin and err.status_code in (400, 401, 403):
                    api.login_pin(pin)
                else:
                    raise
        if not api.session_token:
            raise ValueError("Geen sessietoken")
        return api.api_key, api.private_key, api.session_token

    async def async_step_existing(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Gebruik bestaande waarden uit creds.json."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = str(user_input.get(CONF_API_KEY, "")).strip()
            private_key = str(user_input.get(CONF_PRIVATE_KEY, "")).strip()
            session = str(user_input.get(CONF_SESSION, "") or "").strip() or None
            pin = str(user_input.get(CONF_PIN, "") or "").strip() or None
            if pin is not None and not _valid_pin(pin):
                errors[CONF_PIN] = "invalid_pin"
            elif not api_key or not private_key:
                errors["base"] = "invalid_credentials"
            else:
                try:
                    out = await self.hass.async_add_executor_job(
                        self._validate_existing,
                        api_key,
                        private_key,
                        session,
                        pin,
                    )
                except PDirectApiError as err:
                    _LOGGER.warning(
                        "P-Direkt bestaande creds mislukt (HTTP %s)",
                        err.status_code,
                    )
                    errors["base"] = "invalid_auth"
                except ValueError:
                    errors["base"] = "missing_session_or_pin"
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning(
                        "P-Direkt bestaande creds fout: %s", type(err).__name__
                    )
                    errors["base"] = "cannot_connect"
                else:
                    out_api_key, out_private_key, out_session = out
                    data = {
                        CONF_API_KEY: out_api_key,
                        CONF_PRIVATE_KEY: out_private_key,
                        CONF_SESSION: out_session,
                    }
                    if pin:
                        data[CONF_PIN] = pin
                    return self.async_create_entry(
                        title="P-Direkt",
                        data=data,
                    )
        return self.async_show_form(
            step_id="existing",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_API_KEY): str,
                    vol.Required(CONF_PRIVATE_KEY): str,
                    vol.Optional(CONF_SESSION): str,
                    vol.Optional(CONF_PIN): str,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """Start opnieuw inloggen als de sessie verlopen is."""
        self._entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Vraag de PIN om een nieuwe sessie te krijgen."""
        errors: dict[str, str] = {}
        entry = self._entry or self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        if entry is None:
            return self.async_abort(reason="reauth_failed")
        if user_input is not None:
            pin = str(user_input.get(CONF_PIN, "")).strip()
            if not _valid_pin(pin):
                errors[CONF_PIN] = "invalid_pin"
            else:
                try:
                    api = PDirectAPI(
                        api_key=entry.data[CONF_API_KEY],
                        private_key=entry.data[CONF_PRIVATE_KEY],
                    )
                    await self.hass.async_add_executor_job(api.login_pin, pin)
                except PDirectApiError as err:
                    _LOGGER.warning(
                        "P-Direkt opnieuw inloggen mislukt (HTTP %s)",
                        err.status_code,
                    )
                    errors["base"] = "pin_failed"
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning(
                        "P-Direkt opnieuw inloggen fout: %s",
                        type(err).__name__,
                    )
                    errors["base"] = "cannot_connect"
                else:
                    if not api.session_token:
                        errors["base"] = "pin_failed"
                    else:
                        new_data = {
                            **entry.data,
                            CONF_SESSION: api.session_token,
                            CONF_PIN: pin,
                        }
                        self.hass.config_entries.async_update_entry(
                            entry, data=new_data
                        )
                        await self.hass.config_entries.async_reload(
                            entry.entry_id
                        )
                        return self.async_abort(reason="reauth_successful")
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PIN): str}),
            errors=errors,
            description_placeholders={"name": entry.title},
        )
