#!/usr/bin/env python3
"""
P-Direkt MCP-server (Model Context Protocol, stdio).

Stelt read-only tools beschikbaar aan AI-clients (Claude Desktop, andere
MCP-clients) om vragen te beantwoorden over je eigen P-Direkt-gegevens
(verlof, salarisoverzicht, personeelskaart, status). Met PDIREKT_ALLOW_WRITE=1
komen daar optioneel schrijftools bij (api_write, submit_form, register_leave,
change_leave, delete_leave).

Veiligheid:
- Standaard alleen read-only. Schrijfacties zijn opt-in via
  PDIREKT_ALLOW_WRITE=1 en kunnen echte P-Direkt-gegevens wijzigen.
- Gevoelige persoonsgegevens (RIN, bankrekening, telefoon, e-mail, adres,
  geboortedatum) worden standaard gemaskeerd; per tool kun je
  include_sensitive=true meegeven als je dat expliciet wilt.
- Credentials komen uit PDIREKT_CREDS (default: creds.json naast dit script).
  Zet creds.json nooit in git en deel hem niet.
"""
import json
import os
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pdirekt_api as p  # noqa: E402

SERVER_INFO = {"name": "pdirekt-mcp", "version": "0.1.0"}
PROTOCOL_VERSION = "2024-11-05"

SENSITIVE_KEYS = {
    "rin", "bsn", "bankaccount", "iban", "phoneprivate", "phonebusiness",
    "phone", "contact", "email", "username", "dateofbirth", "birthplace",
    "street", "houseno", "housenumber", "addition", "postalcode",
    "residence", "line1", "line2", "line3", "line4", "streetHouseno",
    "postcodePlace", "partnerName",
}
READ_ONLY_FORM_EVENTS = {
    "INIT", "RUNNING", "GET_PREFIXES", "GET_PATTERN", "CALCULATE",
    "CALCULATE_DISTANCE", "CHECK_POSTCODE", "CHECK_OSV_WWV", "CHECK",
}
WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
WRITE_BASES = ("/api/v1", "/salary/v1", "/api_maint/v1", "/api_reg/v1", "/upload/v1")

_client = None


def write_tools_enabled():
    return os.environ.get("PDIREKT_ALLOW_WRITE", "").lower() in ("1", "true", "yes")


def _validate_base_path(base, path):
    if base not in WRITE_BASES:
        raise ValueError(
            "base moet een van deze zijn: " + ", ".join(WRITE_BASES))
    if not isinstance(path, str) or not path.startswith("/") or ".." in path:
        raise ValueError("path moet met '/' beginnen en mag geen '..' bevatten")
    return base, path


def _iso_date(value, field):
    text = str(value or "").strip()
    try:
        parsed = date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{field} moet een datum zijn als JJJJ-MM-DD") from exc
    return parsed.isoformat()


def _hours(value, field="hours", allow_zero=False):
    try:
        hours = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} moet een getal zijn") from exc
    if hours < 0 or (hours == 0 and not allow_zero):
        raise ValueError(f"{field} moet groter dan 0 zijn")
    return hours


def _safe_path_part(value, field):
    text = str(value or "").strip()
    if (not text or "/" in text or "\\" in text or ".." in text
            or any(char.isspace() for char in text)):
        raise ValueError(f"{field} bevat ongeldige tekens")
    return text


def get_client():
    global _client
    if _client is not None:
        return _client
    path = os.environ.get("PDIREKT_CREDS", os.path.join(HERE, "creds.json"))
    if not os.path.exists(path):
        raise RuntimeError(
            f"Credentials niet gevonden: {path}. "
            "Maak eerst creds.json met: python3 pdirekt_api.py auth --qr '...' --pin '<jouw-pin>' --save creds.json"
        )
    c = p.load_creds(path)
    _client = p.PDirectAPI(
        api_key=c.get("apiKey"), private_key=c.get("privateKey"),
        session=c.get("session"),
        verbose=os.environ.get("PDIREKT_VERBOSE") == "1",
    )
    return _client


def redact_sensitive(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if str(k).lower() in {s.lower() for s in SENSITIVE_KEYS}:
                if isinstance(v, (dict, list)):
                    out[k] = redact_sensitive(v)
                elif v in (None, "", 0, False):
                    out[k] = v
                else:
                    out[k] = "[verborgen]"
            else:
                out[k] = redact_sensitive(v)
        return out
    if isinstance(obj, list):
        return [redact_sensitive(x) for x in obj]
    return obj


def tool_defs():
    employee_props = {
        "include_sensitive": {"type": "boolean", "default": False,
                              "description": "Neem echte persoonsgegevens op (standaard gemaskeerd)."}
    }
    tools = [
        {"name": "get_leave_balance_total",
         "description": "Totaal resterend verlof (uren en weken).",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "get_leave_balance",
         "description": "Verlofsoorten met recht, restant en vervaldatum.",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "get_next_pay",
         "description": "Aantal dagen tot de volgende salarisbetaling.",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "get_next_leave",
         "description": "Eerstvolgende geplande afwezigheid/verlof.",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "get_bevallingsverlof",
         "description": "Bevallingsverlofdagen.",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "get_employee",
         "description": "Personeelskaart (werk, persoonlijk, adres, contact).",
         "inputSchema": {"type": "object", "properties": employee_props}},
        {"name": "get_employee_job",
         "description": "Functie, organisatie, contract en zakelijke contactgegevens.",
         "inputSchema": {"type": "object", "properties": employee_props}},
        {"name": "get_employee_study",
         "description": "Geregistreerde opleidingen.",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "get_authorisation",
         "description": "Processen/functies waarvoor de medewerker geautoriseerd is.",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "get_salary_overview",
         "description": "Overzicht van beschikbare salarisstroken/jaaropgaven.",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "get_leave_requests",
         "description": "Lijst van verlofregistraties (datum, soort, uren, status, id).",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "get_leave_types",
         "description": "Beschikbare verlofsoorten en saldo op een datum (standaard vandaag).",
         "inputSchema": {
             "type": "object",
             "properties": {
                 "date": {"type": "string",
                          "description": "Datum JJJJ-MM-DD (optioneel, standaard vandaag)"},
             },
         }},
        {"name": "get_maintenance_status",
         "description": "Onderhoudsstatus van P-Direkt.",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "get_registration_status",
         "description": "Registratiestatus van dit device (STATUS_OK is '2').",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "form_readonly",
         "description": "Read-only formulieractie (INIT/RUNNING/CALCULATE/CHECK e.d.) "
                        "met scenario, event en optionele specialData.",
         "inputSchema": {
             "type": "object",
             "properties": {
                 "scenario": {"type": "string",
                              "description": "Bijv. IKB, YWGV, TRAJECT, YOV4, YZVF, YHYB, YRBV, YZSV, YAGV, YGUK"},
                 "event": {"type": "string",
                           "description": "Read-only event, bijv. INIT, RUNNING, CALCULATE, CHECK_POSTCODE"},
                 "specialData": {"type": "object"},
                 "include_sensitive": {"type": "boolean", "default": False,
                                       "description": "Neem echte persoonsgegevens op (standaard gemaskeerd)."},
             },
             "required": ["scenario", "event"],
         }},
        {"name": "api_get",
         "description": "Willekeurige read-only GET op de P-Direkt API.",
         "inputSchema": {
             "type": "object",
             "properties": {
                 "base": {"type": "string", "default": "/api/v1",
                          "description": "/api/v1, /salary/v1, /api_maint/v1 of /api_reg/v1"},
                 "path": {"type": "string", "description": "Pad, bijv. /employee"},
                 "include_sensitive": {"type": "boolean", "default": False,
                                       "description": "Neem echte persoonsgegevens op (standaard gemaskeerd)."},
             },
             "required": ["path"],
         }},
    ]
    if write_tools_enabled():
        tools.extend([
            {"name": "api_write",
             "description": "Schrijfactie (POST/PUT/PATCH/DELETE) op de P-Direkt API. "
                            "Let op: dit wijzigt echte P-Direkt-gegevens. Alleen actief "
                            "met PDIREKT_ALLOW_WRITE=1.",
             "inputSchema": {
                 "type": "object",
                 "properties": {
                     "method": {"type": "string", "enum": list(WRITE_METHODS)},
                     "base": {"type": "string", "default": "/api/v1",
                              "description": "/api/v1, /salary/v1, /api_maint/v1, /api_reg/v1 of /upload/v1"},
                     "path": {"type": "string", "description": "Pad, bijv. /form"},
                     "data": {"type": "object", "description": "JSON-object voor de requestbody"},
                     "include_sensitive": {"type": "boolean", "default": False,
                                           "description": "Neem echte persoonsgegevens in de respons op."},
                 },
                 "required": ["method", "path"],
             }},
            {"name": "submit_form",
             "description": "Verstuur POST /api/v1/form met scenario, event (bijv. SEND/SAVE) "
                            "en optionele specialData. Wijzigt echte gegevens. Alleen actief "
                            "met PDIREKT_ALLOW_WRITE=1.",
             "inputSchema": {
                 "type": "object",
                 "properties": {
                     "scenario": {"type": "string",
                                  "description": "Bijv. IKB, YWGV, TRAJECT, YOV4, YZVF, YHYB, YRBV, YZSV, YAGV, YGUK"},
                     "event": {"type": "string",
                               "description": "bijv. SEND, SAVE, CHECK"},
                     "specialData": {"type": "object"},
                     "include_sensitive": {"type": "boolean", "default": False,
                                           "description": "Neem echte persoonsgegevens in de respons op."},
                 },
                 "required": ["scenario", "event"],
             }},
            {"name": "register_leave",
             "description": "Registreer verlof via POST /api/v1/leave. Gebruik check_only=true "
                            "om alleen te controleren zonder op te slaan. Alleen actief met "
                            "PDIREKT_ALLOW_WRITE=1.",
             "inputSchema": {
                 "type": "object",
                 "properties": {
                     "start_date": {"type": "string", "description": "JJJJ-MM-DD"},
                     "end_date": {"type": "string", "description": "JJJJ-MM-DD"},
                     "absence_type": {"type": "string",
                                      "description": "Code uit get_leave_types, bijv. 0110"},
                     "hours": {"type": "number", "description": "Aantal uren"},
                     "check_only": {"type": "boolean", "default": False,
                                    "description": "true = alleen controleren; false = registreren"},
                     "include_sensitive": {"type": "boolean", "default": False},
                 },
                 "required": ["start_date", "end_date", "absence_type", "hours"],
             }},
            {"name": "change_leave",
             "description": "Wijzig een verlofregistratie via POST /api/v1/leaveChange. "
                            "Alleen actief met PDIREKT_ALLOW_WRITE=1.",
             "inputSchema": {
                 "type": "object",
                 "properties": {
                     "old_start_date": {"type": "string"},
                     "old_end_date": {"type": "string"},
                     "old_absence_type": {"type": "string"},
                     "old_hours": {"type": "number"},
                     "new_start_date": {"type": "string"},
                     "new_end_date": {"type": "string"},
                     "new_absence_type": {"type": "string"},
                     "new_hours": {"type": "number"},
                     "check_only": {"type": "boolean", "default": False},
                     "include_sensitive": {"type": "boolean", "default": False},
                 },
                 "required": ["old_start_date", "old_end_date", "old_absence_type",
                              "old_hours", "new_start_date", "new_end_date",
                              "new_absence_type", "new_hours"],
             }},
            {"name": "delete_leave",
             "description": "Verwijder een verlofregistratie via POST "
                            "/api/v1/leaveDelete/{request_id}/{status}. Alleen actief met "
                            "PDIREKT_ALLOW_WRITE=1.",
             "inputSchema": {
                 "type": "object",
                 "properties": {
                     "request_id": {"type": "string"},
                     "status": {"type": "string", "default": "POSTED"},
                     "include_sensitive": {"type": "boolean", "default": False},
                 },
                 "required": ["request_id"],
             }},
        ])
    return tools


def call_tool(name, args):
    args = args or {}
    cli = get_client()
    if name == "get_leave_balance_total":
        return cli.call("GET", "/leaveBalanceTotal", base="/api/v1")
    if name == "get_leave_balance":
        return cli.call("GET", "/leaveBalance", base="/api/v1")
    if name == "get_next_pay":
        return cli.call("GET", "/nextPay", base="/api/v1")
    if name == "get_next_leave":
        return cli.call("GET", "/nextLeave", base="/api/v1")
    if name == "get_bevallingsverlof":
        return cli.call("GET", "/bevallingsverlof", base="/api/v1")
    if name == "get_employee":
        return cli.call("GET", "/employee", base="/api/v1")
    if name == "get_employee_job":
        return cli.call("GET", "/employeeJob", base="/api/v1")
    if name == "get_employee_study":
        return cli.call("GET", "/employeeStudy", base="/api/v1")
    if name == "get_authorisation":
        return cli.call("GET", "/authorisation", base="/api/v1")
    if name == "get_salary_overview":
        return cli.call("GET", "/overview", base="/salary/v1")
    if name == "get_leave_requests":
        return cli.call("GET", "/leave", base="/api/v1")
    if name == "get_leave_types":
        day = args.get("date") or date.today().isoformat()
        day = _iso_date(day, "date")
        return cli.call("GET", f"/leaveTypes/{day}", base="/api/v1")
    if name == "get_maintenance_status":
        return cli.call("GET", "/status/status", base="/api_maint/v1")
    if name == "get_registration_status":
        return cli.call("GET", "/registrationStatus", base="/api_reg/v1")
    if name == "form_readonly":
        scenario = str(args.get("scenario", "")).upper()
        event = str(args.get("event", "")).upper()
        if not scenario or event not in READ_ONLY_FORM_EVENTS:
            raise ValueError(
                f"Alleen read-only events toegestaan: {sorted(READ_ONLY_FORM_EVENTS)}")
        body = {"scenario": scenario, "event": event}
        if "specialData" in args:
            body["specialData"] = args.get("specialData")
        return cli.call("POST", "/form", base="/api/v1", data=body)
    if name == "api_get":
        base = args.get("base", "/api/v1")
        path = str(args.get("path", ""))
        if base not in ("/api/v1", "/salary/v1", "/api_maint/v1", "/api_reg/v1"):
            raise ValueError("base moet /api/v1, /salary/v1, /api_maint/v1 of /api_reg/v1 zijn")
        if not path.startswith("/") or ".." in path:
            raise ValueError("path moet met '/' beginnen en mag geen '..' bevatten")
        return cli.call("GET", path, base=base)
    if name == "api_write":
        if not write_tools_enabled():
            raise ValueError("Schrijfacties staan uit; start de server met PDIREKT_ALLOW_WRITE=1")
        method = str(args.get("method", "")).upper()
        if method not in WRITE_METHODS:
            raise ValueError("method moet POST, PUT, PATCH of DELETE zijn")
        base, path = _validate_base_path(
            args.get("base", "/api/v1"), str(args.get("path", "")))
        data = args.get("data")
        if data is not None and not isinstance(data, dict):
            raise ValueError("data moet een JSON-object zijn")
        return cli.call(method, path, base=base, data=data)
    if name == "submit_form":
        if not write_tools_enabled():
            raise ValueError("Schrijfacties staan uit; start de server met PDIREKT_ALLOW_WRITE=1")
        scenario = str(args.get("scenario", "")).upper()
        event = str(args.get("event", "")).upper()
        if not scenario or not event:
            raise ValueError("scenario en event zijn verplicht")
        body = {"scenario": scenario, "event": event}
        if "specialData" in args:
            body["specialData"] = args.get("specialData")
        return cli.call("POST", "/form", base="/api/v1", data=body)
    if name == "register_leave":
        if not write_tools_enabled():
            raise ValueError("Schrijfacties staan uit; start de server met PDIREKT_ALLOW_WRITE=1")
        start = _iso_date(args.get("start_date"), "start_date")
        end = _iso_date(args.get("end_date"), "end_date")
        if end < start:
            raise ValueError("end_date mag niet voor start_date liggen")
        body = {
            "startDate": start,
            "endDate": end,
            "absenceType": str(args.get("absence_type") or "").strip(),
            "hours": _hours(args.get("hours")),
            "checkOnly": bool(args.get("check_only", False)),
        }
        if not body["absenceType"]:
            raise ValueError("absence_type is verplicht")
        return cli.call("POST", "/leave", base="/api/v1", data=body)
    if name == "change_leave":
        if not write_tools_enabled():
            raise ValueError("Schrijfacties staan uit; start de server met PDIREKT_ALLOW_WRITE=1")
        old_start = _iso_date(args.get("old_start_date"), "old_start_date")
        old_end = _iso_date(args.get("old_end_date"), "old_end_date")
        new_start = _iso_date(args.get("new_start_date"), "new_start_date")
        new_end = _iso_date(args.get("new_end_date"), "new_end_date")
        if old_end < old_start or new_end < new_start:
            raise ValueError("einddatum mag niet voor startdatum liggen")
        body = {
            "startDateOld": old_start,
            "endDateOld": old_end,
            "absenceTypeOld": str(args.get("old_absence_type") or "").strip(),
            "hoursOld": _hours(args.get("old_hours"), "old_hours", allow_zero=True),
            "startDate": new_start,
            "endDate": new_end,
            "absenceType": str(args.get("new_absence_type") or "").strip(),
            "hours": _hours(args.get("new_hours"), "new_hours"),
            "checkOnly": bool(args.get("check_only", False)),
        }
        if not body["absenceTypeOld"] or not body["absenceType"]:
            raise ValueError("absence_type is verplicht")
        return cli.call("POST", "/leaveChange", base="/api/v1", data=body)
    if name == "delete_leave":
        if not write_tools_enabled():
            raise ValueError("Schrijfacties staan uit; start de server met PDIREKT_ALLOW_WRITE=1")
        request_id = _safe_path_part(args.get("request_id"), "request_id")
        status = _safe_path_part(args.get("status", "POSTED"), "status")
        return cli.call(
            "POST", f"/leaveDelete/{request_id}/{status}", base="/api/v1"
        )
    raise ValueError(f"Onbekende tool: {name}")


def handle(msg):
    """Verwerk één JSON-RPC bericht; retourneer dict of None (notificatie)."""
    if not isinstance(msg, dict):
        return {"jsonrpc": "2.0", "id": None,
                "error": {"code": -32600, "message": "Invalid Request"}}
    method = msg.get("method")
    mid = msg.get("id")
    params = msg.get("params") or {}
    if mid is None:
        return None  # notificatie (bv. notifications/initialized)
    try:
        if method == "initialize":
            result = {
                "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": tool_defs()}
        elif method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            try:
                data = call_tool(name, args)
                if not args.get("include_sensitive"):
                    data = redact_sensitive(data)
                result = {"content": [{
                    "type": "text",
                    "text": json.dumps(data, ensure_ascii=False, indent=2),
                }], "isError": False}
            except Exception as exc:
                result = {"content": [{
                    "type": "text",
                    "text": f"Fout: {exc}",
                }], "isError": True}
        elif method in ("resources/list",):
            result = {"resources": []}
        elif method in ("prompts/list",):
            result = {"prompts": []}
        else:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32601, "message": f"Method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}
    except Exception as exc:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32603, "message": str(exc)}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception as exc:
            out = {"jsonrpc": "2.0", "id": None,
                   "error": {"code": -32700, "message": f"Parse error: {exc}"}}
        else:
            if isinstance(msg, list):
                out = [r for r in (handle(m) for m in msg) if r is not None]
                if not out:
                    continue
            else:
                out = handle(msg)
                if out is None:
                    continue
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
