"""Sensoren voor de P-Direkt integratie."""

from __future__ import annotations

from datetime import date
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
    SensorEntityDescription(
        key="vacation_hours",
        translation_key="vacation_hours",
        icon="mdi:beach",
        native_unit_of_measurement="uur",
        suggested_display_precision=2,
    ),
    SensorEntityDescription(
        key="ikb_received_hours",
        translation_key="ikb_received_hours",
        icon="mdi:gift",
        native_unit_of_measurement="uur",
        suggested_display_precision=2,
    ),
    SensorEntityDescription(
        key="ikb_savings_hours",
        translation_key="ikb_savings_hours",
        icon="mdi:piggy-bank",
        native_unit_of_measurement="uur",
        suggested_display_precision=2,
    ),
    SensorEntityDescription(
        key="ikb_total_hours",
        translation_key="ikb_total_hours",
        icon="mdi:wallet",
        native_unit_of_measurement="uur",
        suggested_display_precision=2,
    ),
    SensorEntityDescription(
        key="ikb_budget",
        translation_key="ikb_budget",
        icon="mdi:cash-multiple",
        native_unit_of_measurement="EUR",
        suggested_display_precision=2,
    ),
    SensorEntityDescription(
        key="special_leave_types",
        translation_key="special_leave_types",
        icon="mdi:calendar-star",
    ),
    SensorEntityDescription(
        key="leave_types_count",
        translation_key="leave_types_count",
        icon="mdi:format-list-bulleted",
    ),
    SensorEntityDescription(
        key="leave_balance_count",
        translation_key="leave_balance_count",
        icon="mdi:scale-balance",
    ),
    SensorEntityDescription(
        key="leave_requests_count",
        translation_key="leave_requests_count",
        icon="mdi:calendar-check",
    ),
    SensorEntityDescription(
        key="next_leave_start",
        translation_key="next_leave_start",
        icon="mdi:calendar-start",
    ),
    SensorEntityDescription(
        key="salary_documents_count",
        translation_key="salary_documents_count",
        icon="mdi:file-document-multiple",
    ),
)


def _section(data: Any, name: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {}
    value = data.get(name)
    return value if isinstance(value, dict) else {}


def _as_list(data: Any, name: str) -> list[Any]:
    if not isinstance(data, dict):
        return []
    value = data.get(name)
    return value if isinstance(value, list) else []


def _int_or_none(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _float_or_none(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _leave_type_item(data: Any, code: str) -> dict[str, Any]:
    for item in _as_list(data, "leave_types"):
        if isinstance(item, dict) and str(item.get("absenceType")) == code:
            return item
    return {}


def _leave_type_remaining(data: Any, code: str) -> float | None:
    item = _leave_type_item(data, code)
    remaining = _float_or_none(item.get("remaining"))
    return None if remaining is None else round(remaining, 2)


def _future_requests(data: Any) -> list[dict[str, Any]]:
    today = date.today().isoformat()
    items = [
        item
        for item in _as_list(data, "leave_requests")
        if isinstance(item, dict)
        and str(item.get("startDate") or "") >= today
        and str(item.get("startDate") or "")
    ]
    items.sort(
        key=lambda item: (
            str(item.get("startDate") or ""),
            str(item.get("endDate") or ""),
        )
    )
    return items


def _request_attrs(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item.get("requestId"),
        "start": item.get("startDate"),
        "eind": item.get("endDate"),
        "uren": item.get("durationHours"),
        "soort": item.get("absenceText"),
        "status": item.get("status"),
        "wijzigbaar": item.get("actionModify") == "X",
        "verwijderbaar": item.get("actionDelete") == "X",
    }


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
    if key == "vacation_hours":
        return _leave_type_remaining(data, "0110")
    if key == "ikb_received_hours":
        return _leave_type_remaining(data, "0700")
    if key == "ikb_savings_hours":
        return _leave_type_remaining(data, "0710")
    if key == "ikb_total_hours":
        if not isinstance(data, dict) or "leave_types" not in data:
            return None
        values = [
            _leave_type_remaining(data, "0700"),
            _leave_type_remaining(data, "0710"),
        ]
        present = [value for value in values if value is not None]
        return round(sum(present), 2) if present else None
    if key == "leave_types_count":
        if not isinstance(data, dict) or "leave_types" not in data:
            return None
        count = 0
        for item in _as_list(data, "leave_types"):
            if not isinstance(item, dict):
                continue
            remaining = _float_or_none(item.get("remaining"))
            if remaining is not None and remaining > 0:
                count += 1
        return count
    if key == "leave_balance_count":
        if not isinstance(data, dict) or "leave_balance" not in data:
            return None
        return len(_as_list(data, "leave_balance"))
    if key == "leave_requests_count":
        if not isinstance(data, dict) or "leave_requests" not in data:
            return None
        return len(_as_list(data, "leave_requests"))
    if key == "next_leave_start":
        future = _future_requests(data)
        return future[0].get("startDate") if future else None
    if key == "salary_documents_count":
        overview = _section(data, "salary_overview")
        docs = overview.get("salaryDocuments")
        return len(docs) if isinstance(docs, list) else None
    if key == "ikb_budget":
        if not isinstance(data, dict) or "ikb_init" not in data:
            return None
        value = _float_or_none(_section(data, "ikb_init").get("budget"))
        return None if value is None else round(value, 2)
    if key == "special_leave_types":
        if not isinstance(data, dict) or "special_leave" not in data:
            return None
        return len(_as_list(data, "special_leave"))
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
        key = self.entity_description.key
        data = self.coordinator.data
        if key == "next_leave_days":
            next_leave = _section(data, "next_leave")
            return {
                "future_leave": next_leave.get("futureLeave"),
                "image": next_leave.get("image"),
            }
        if key in ("vacation_hours", "ikb_received_hours", "ikb_savings_hours"):
            code = {
                "vacation_hours": "0110",
                "ikb_received_hours": "0700",
                "ikb_savings_hours": "0710",
            }[key]
            item = _leave_type_item(data, code)
            return {
                "code": code,
                "naam": item.get("absenceText"),
                "bijzonder": item.get("special"),
                "details": item.get("details"),
            }
        if key == "ikb_total_hours":
            parts = []
            for code in ("0700", "0710"):
                item = _leave_type_item(data, code)
                if item:
                    parts.append({
                        "code": code,
                        "naam": item.get("absenceText"),
                        "saldo": item.get("remaining"),
                    })
            return {"onderdelen": parts}
        if key == "leave_types_count":
            return {
                "soorten": [
                    {
                        "code": item.get("absenceType"),
                        "naam": item.get("absenceText"),
                        "saldo": item.get("remaining"),
                        "bijzonder": item.get("special"),
                    }
                    for item in _as_list(data, "leave_types")
                    if isinstance(item, dict)
                ]
            }
        if key == "leave_balance_count":
            return {
                "regels": [
                    {
                        "type": item.get("timeType"),
                        "omschrijving": item.get("timeTypeText"),
                        "recht": item.get("entitlement"),
                        "restant": item.get("remaining"),
                        "overdraagbaar": item.get("transferable"),
                        "overdracht_datum": item.get("transferDatum") or None,
                    }
                    for item in _as_list(data, "leave_balance")
                    if isinstance(item, dict)
                ]
            }
        if key == "leave_requests_count":
            requests = [
                item for item in _as_list(data, "leave_requests")
                if isinstance(item, dict)
            ]
            requests.sort(
                key=lambda item: str(item.get("startDate") or ""), reverse=True
            )
            return {
                "komend": [_request_attrs(item) for item in _future_requests(data)],
                "registraties": [_request_attrs(item) for item in requests],
            }
        if key == "next_leave_start":
            future = _future_requests(data)
            if not future:
                return {}
            first = future[0]
            return {
                "eind": first.get("endDate"),
                "soort": first.get("absenceText"),
                "uren": first.get("durationHours"),
                "status": first.get("status"),
                "id": first.get("requestId"),
            }
        if key == "salary_documents_count":
            overview = _section(data, "salary_overview")
            docs = overview.get("salaryDocuments")
            docs = docs if isinstance(docs, list) else []
            return {
                "volledig": overview.get("complete"),
                "documenten": [
                    {
                        "id": item.get("documentId"),
                        "naam": item.get("name"),
                        "type": item.get("documentType"),
                    }
                    for item in docs
                    if isinstance(item, dict)
                ],
            }
        if key == "ikb_budget":
            ikb = _section(data, "ikb_init")
            uitgaven = ikb.get("uitgaven")
            uitgaven = uitgaven if isinstance(uitgaven, list) else []
            return {
                "jaar": ikb.get("jaar"),
                "maand": ikb.get("maand"),
                "fiscale_ruimte": ikb.get("fiscaleRuimte"),
                "ikb_dicht": ikb.get("ikbDicht"),
                "ikb_dicht_vanaf": ikb.get("ikbDichtVanaf"),
                "loonbeslag": ikb.get("loonbeslag"),
                "budget_maandelijks_uitbetalen": ikb.get("budgetMaandelijksUitbetalen"),
                "uitgaven": [
                    {
                        "product": item.get("product"),
                        "maand": item.get("maand"),
                        "doel": item.get("doel"),
                        "bedrag": item.get("bedrag"),
                        "uren": item.get("uren"),
                        "actief": item.get("actief"),
                    }
                    for item in uitgaven
                    if isinstance(item, dict)
                ],
            }
        if key == "special_leave_types":
            return {
                "soorten": [
                    {
                        "code": item.get("absenceType"),
                        "naam": item.get("absenceText"),
                        "uitleg": item.get("explanation"),
                        "info": item.get("info"),
                        "geen_deel_dag": item.get("noPartialDay"),
                        "alleen_enkele_dag": item.get("onlySingleDay"),
                    }
                    for item in _as_list(data, "special_leave")
                    if isinstance(item, dict)
                ]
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
