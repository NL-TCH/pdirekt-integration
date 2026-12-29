#!/usr/bin/env python3
"""
Kleine lokale HTTP-bridge tussen Home Assistant en de P-Direkt API.

Waarom een bridge? Home Assistant REST-sensoren kunnen geen AES-token/body
berekenen. Deze bridge draait lokaal naast Home Assistant, houdt de
credentials lokaal en biedt simpele read-only JSON-endpoints aan.

Start:
    python3 ha_bridge.py --creds creds.json --host 127.0.0.1 --port 8765

Endpoints (allemaal GET, JSON):
    /health
    /pdirekt/leave_balance_total   -> {"hours": ..., "weeks": ...}
    /pdirekt/leave_balance
    /pdirekt/next_pay              -> {"dagen": ...}
    /pdirekt/next_leave
    /pdirekt/bevallingsverlof
    /pdirekt/employee              -> optioneel ?sensitive=1
    /pdirekt/employee_job          -> optioneel ?sensitive=1
    /pdirekt/employee_study
    /pdirekt/authorisation
    /pdirekt/salary_overview
    /pdirekt/maintenance
    /pdirekt/registration_status

Beveiliging:
- Bindt standaard alleen op 127.0.0.1.
- Gebruik --token <geheim> en stuur header X-Auth-Token (of ?token=) als je
  de bridge op je LAN wilt aanbieden. Zet hem nooit direct op internet.
- Geen schrijf-endpoints.
"""
import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pdirekt_api as p  # noqa: E402

SENSITIVE_KEYS = {
    "rin", "bsn", "bankaccount", "iban", "phoneprivate", "phonebusiness",
    "phone", "contact", "email", "username", "dateofbirth", "birthplace",
    "street", "number", "addition", "postalcode", "residence", "line1",
    "line2", "line3", "line4", "streethouseno", "postcodeplace", "partnername",
}

CLIENT = None
CACHE = {}
CACHE_TTL = 60.0
CACHE_LOCK = threading.Lock()


def redact(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if str(k).lower() in SENSITIVE_KEYS:
                out[k] = v if v in (None, "", 0, False) else "[verborgen]"
            else:
                out[k] = redact(v)
        return out
    if isinstance(obj, list):
        return [redact(x) for x in obj]
    return obj


def fetch_cached(key, fn):
    now = time.time()
    with CACHE_LOCK:
        hit = CACHE.get(key)
        if hit and now - hit[0] < CACHE_TTL:
            return hit[1]
    data = fn()
    with CACHE_LOCK:
        CACHE[key] = (now, data)
    return data


ROUTES = {
    "/pdirekt/leave_balance_total": lambda q: CLIENT.call("GET", "/leaveBalanceTotal"),
    "/pdirekt/leave_balance": lambda q: CLIENT.call("GET", "/leaveBalance"),
    "/pdirekt/next_pay": lambda q: CLIENT.call("GET", "/nextPay"),
    "/pdirekt/next_leave": lambda q: CLIENT.call("GET", "/nextLeave"),
    "/pdirekt/bevallingsverlof": lambda q: CLIENT.call("GET", "/bevallingsverlof"),
    "/pdirekt/employee": lambda q: CLIENT.call("GET", "/employee"),
    "/pdirekt/employee_job": lambda q: CLIENT.call("GET", "/employeeJob"),
    "/pdirekt/employee_study": lambda q: CLIENT.call("GET", "/employeeStudy"),
    "/pdirekt/authorisation": lambda q: CLIENT.call("GET", "/authorisation"),
    "/pdirekt/salary_overview": lambda q: CLIENT.call("GET", "/salaryOverview"),
    "/pdirekt/maintenance": lambda q: CLIENT.call("GET", "/status/status", base="/api_maint/v1"),
    "/pdirekt/registration_status": lambda q: CLIENT.call("GET", "/registrationStatus", base="/api_reg/v1"),
}


class Handler(BaseHTTPRequestHandler):
    auth_token = None
    server_version = "pdirekt-bridge/0.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("[bridge] " + (fmt % args) + "\n")

    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        q = parse_qs(parsed.query)
        if parsed.path == "/health":
            return self._send(200, {"status": "ok"})
        if self.auth_token:
            tok = self.headers.get("X-Auth-Token") or (q.get("token", [None])[0])
            if tok != self.auth_token:
                return self._send(401, {"error": "unauthorized"})
        if parsed.path not in ROUTES:
            return self._send(404, {"error": "not found", "paths": sorted(ROUTES)})
        try:
            data = fetch_cached(parsed.path, lambda: ROUTES[parsed.path](q))
            if parsed.path.startswith("/pdirekt/employee") and q.get("sensitive", ["0"])[0] not in ("1", "true"):
                data = redact(data)
            return self._send(200, data)
        except Exception as exc:
            return self._send(502, {"error": str(exc)})


def main():
    global CLIENT, CACHE_TTL
    ap = argparse.ArgumentParser(description="Lokale HTTP-bridge voor Home Assistant")
    ap.add_argument("--creds", default=os.path.join(HERE, "creds.json"))
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--token", default=os.environ.get("PDIREKT_BRIDGE_TOKEN"),
                    help="optionele auth-token (header X-Auth-Token of ?token=)")
    ap.add_argument("--cache-ttl", type=float, default=60.0)
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    CACHE_TTL = args.cache_ttl
    c = p.load_creds(args.creds)
    CLIENT = p.PDirectAPI(api_key=c["apiKey"], private_key=c["privateKey"],
                          session=c.get("session"), verbose=args.verbose)
    Handler.auth_token = args.token
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"P-Direkt bridge luistert op http://{args.host}:{args.port} "
          f"(endpoints: {', '.join(sorted(ROUTES))})", file=sys.stderr)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
