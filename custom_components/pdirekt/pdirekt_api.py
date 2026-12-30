#!/usr/bin/env python3
"""
Mini-client voor de App-Direkt (P-Direkt) mobiele API (v1.26). Onofficieel,
niet gelieerd aan P-Direkt of het ministerie van BZK. Bedoeld voor gebruik
met je eigen account en eigen apparaat.

Wat het script doet
-------------------
1. QR-activatie (optioneel als je nog geen API_KEY/PRIVATE_KEY hebt):
   QR-string is "apiKey$tmpPrivateKey" (beide 64 hex tekens = 32 bytes).
   - deviceData = JSON-object (uniqueId, brand, deviceType, deviceId,
     deviceName, model, tablet, osName, osVersion, exception)
   - body = AES-CBC-PKCS7(JSON.stringify(deviceData), key=hex(tmpPrivateKey))
            als uppercase hex: IV(32 hex) || ciphertext
   - POST {base}/api_reg/v1/registration
     headers: API_KEY: <apiKey>
   - response (hex) wordt met tmpPrivateKey ontsleuteld; de 32 ontsleutelde
     bytes zijn de PRIVATE_KEY (de app doet WordArray.toString() -> lowercase
     hex); API_KEY blijft de apiKey uit de QR. (Oudere/variant responses met
     JSON {apiKey, privateKey} worden ook ondersteund.)

2a. PIN instellen (confirmActivationPin, na QR-activatie):
   - POST {base}/api_reg/v1/status
     headers: API_KEY, REQUEST_TOKEN
     body   = AES-CBC-PKCS7(JSON.stringify({"pinStatus":"2","pin":PIN}),
                            key=PRIVATE_KEY)   # "2" = STATUS_OK

2b. PIN-login:
   - REQUEST_TOKEN = AES-CBC-PKCS7(timestamp10 + "$" + apiKey, key=PRIVATE_KEY)
   - POST {base}/api_reg/v1/session   (pad-constante 'session'; niet /auth/pin,
     dat is een expo-router schermroute)
     headers: API_KEY, REQUEST_TOKEN
     body   = AES-CBC-PKCS7(JSON.stringify({"action":"logon","pin":PIN}),
                            key=PRIVATE_KEY)
   - response bevat "session" en "expires".

3. Overige API-calls:
   - headers: API_KEY, SESSION, REQUEST_TOKEN (per request opnieuw!)
   - base-prefixen: /api/v1 (DataClient), /salary/v1 (SalaryClient),
     /upload/v1 (UploadClient), /api_maint/v1 (MaintenanceClient)
   - requestbody (indien aanwezig) wordt met PRIVATE_KEY versleuteld als
     uppercase hex IV||ciphertext; responses worden, als ze hex zijn, met
     PRIVATE_KEY ontsleuteld en als JSON geparsed.

Beveiliging/gebruik
-------------------
- Gebruik alleen je eigen account / eigen QR en sla credentials zorgvuldig op
  (creds.json wordt met mode 0600 geschreven). Deel of commit creds.json nooit.
- De QR is eenmalig en tijdgebonden (server: MSG_ID_QR_CODE_USED / EXPIRED).
- Te vaak een verkeerde PIN proberen kan je account/device blokkeren.
- crypto: gebruikt `cryptography` indien beschikbaar, anders de `openssl` CLI.
"""

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import uuid

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

BASE_URL = "https://api.p-direkt.nl:443"
HEX_RE = re.compile(r"^[0-9A-Fa-f]+$")


class PDirectApiError(RuntimeError):
    """Fout van de P-Direkt API, met optionele HTTP-statuscode."""

    def __init__(self, message: str, status_code: int = None):
        super().__init__(message)
        self.status_code = status_code


# --------------------------------------------------------------------------
# AES-CBC-PKCS7 (compatibel met crypto-js zoals gebruikt door de app)
# --------------------------------------------------------------------------

def _key_bytes(key_hex: str) -> bytes:
    key_hex = key_hex.strip()
    if len(key_hex) % 2:
        raise ValueError("key hex moet een even aantal tekens hebben")
    if not HEX_RE.match(key_hex):
        raise ValueError("key bevat niet-hex tekens")
    key = bytes.fromhex(key_hex)
    if len(key) not in (16, 24, 32):
        raise ValueError("AES-sleutel moet 16/24/32 bytes (32/48/64 hex) zijn")
    return key


def _aes_alg_name(key_len: int) -> str:
    return {16: "aes-128-cbc", 24: "aes-192-cbc", 32: "aes-256-cbc"}[key_len]


def _encrypt_raw(plaintext: bytes, key: bytes, iv: bytes) -> bytes:
    """AES-CBC met PKCS7-padding, retourneert ciphertext bytes."""
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        from cryptography.hazmat.primitives import padding
        padder = padding.PKCS7(128).padder()
        data = padder.update(plaintext) + padder.finalize()
        enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        return enc.update(data) + enc.finalize()
    except ImportError:
        pass
    if not shutil.which("openssl"):
        raise RuntimeError("Geen 'cryptography' en geen 'openssl' beschikbaar")
    p = subprocess.run(
        ["openssl", "enc", "-" + _aes_alg_name(len(key)), "-e",
         "-K", key.hex(), "-iv", iv.hex(), "-nosalt"],
        input=plaintext, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if p.returncode != 0:
        raise RuntimeError("openssl encryptie mislukt: " + p.stderr.decode(errors="replace"))
    return p.stdout


def _decrypt_raw(ciphertext: bytes, key: bytes, iv: bytes) -> bytes:
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        from cryptography.hazmat.primitives import padding
        dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        data = dec.update(ciphertext) + dec.finalize()
        unpadder = padding.PKCS7(128).unpadder()
        return unpadder.update(data) + unpadder.finalize()
    except ImportError:
        pass
    if not shutil.which("openssl"):
        raise RuntimeError("Geen 'cryptography' en geen 'openssl' beschikbaar")
    p = subprocess.run(
        ["openssl", "enc", "-" + _aes_alg_name(len(key)), "-d",
         "-K", key.hex(), "-iv", iv.hex(), "-nosalt"],
        input=ciphertext, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if p.returncode != 0:
        raise RuntimeError("openssl decryptie mislukt: " + p.stderr.decode(errors="replace"))
    return p.stdout


def encrypt_hex(plaintext, key_hex: str, iv: bytes = None) -> str:
    """Plaintext (str/bytes) -> uppercase hex 'IV(32 hex) || ciphertext'."""
    if isinstance(plaintext, str):
        plaintext = plaintext.encode("utf-8")
    key = _key_bytes(key_hex)
    if iv is None:
        iv = os.urandom(16)
    ct = _encrypt_raw(plaintext, key, iv)
    return (iv + ct).hex().upper()


def decrypt_hex(data_hex: str, key_hex: str) -> bytes:
    """'IV(32 hex) || ciphertext' -> plaintext bytes."""
    s = "".join(data_hex.split())
    if len(s) % 2 or not HEX_RE.match(s):
        raise ValueError("geen geldige hex-string")
    raw = bytes.fromhex(s)
    if len(raw) < 32:
        raise ValueError("te kort voor IV+ciphertext")
    key = _key_bytes(key_hex)
    return _decrypt_raw(raw[16:], key, raw[:16])


# --------------------------------------------------------------------------
# App-protocol helpers
# --------------------------------------------------------------------------

def make_token(api_key: str, private_key_hex: str) -> str:
    """REQUEST_TOKEN = AES(timestamp10 + '$' + apiKey, key=PRIVATE_KEY)."""
    ts = str(int(time.time() * 1000))[:10]
    return encrypt_hex(ts + "$" + api_key, private_key_hex)


def looks_like_json(text: str) -> bool:
    t = text.strip()
    return len(t) >= 2 and ((t[0] == "{" and t[-1] == "}") or
                            (t[0] == "[" and t[-1] == "]"))


def looks_like_hex(text: str) -> bool:
    t = "".join(text.split())
    return len(t) >= 32 and len(t) % 2 == 0 and bool(HEX_RE.match(t))


def parse_response(text: str, key_hex: str, label: str = "response"):
    """Response kan plaintext JSON of hex-versleutelde data zijn."""
    t = (text or "").strip()
    if not t:
        return None
    if looks_like_json(t):
        return json.loads(t)
    if looks_like_hex(t):
        try:
            plain = decrypt_hex(t, key_hex)
            ptext = plain.decode("utf-8", "replace").strip()
            if looks_like_json(ptext):
                return json.loads(ptext)
            return ptext
        except Exception as exc:
            raise RuntimeError(f"{label}: hex-response maar ontsleutelen mislukt: {exc}\nraw={t[:200]}")
    return t


def decrypt_api_error(result, key_hex: str):
    """Server-foutmeldingen kunnen een hex-versleutelde 'message' bevatten."""
    if isinstance(result, dict):
        msg = result.get("message")
        if isinstance(msg, str) and looks_like_hex(msg):
            try:
                plain = decrypt_hex(msg, key_hex).decode("utf-8", "replace").strip()
                out = dict(result)
                out["messageDecrypted"] = plain
                return out
            except Exception:
                pass
    return result


def js_json(obj) -> str:
    # React Native JSON.stringify: compact, geen spaties, niet-ASCII ongewijzigd
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def redact_safe(text: str) -> str:
    """Kort/maskeer ruwe tekst voor logging."""
    if text is None:
        return ""
    t = str(text)
    if len(t) > 120:
        t = t[:120] + "..."
    return t


def redact(obj):
    """Verberg geheimen in console-output."""
    secret_keys = ("apikey", "api_key", "privatekey", "private_key", "session",
                   "token", "secret", "pin", "authorization")
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if any(sk in str(k).lower() for sk in secret_keys):
                out[k] = (str(v)[:6] + "...[REDACTED]" if isinstance(v, str) and v else v)
            else:
                out[k] = redact(v)
        return out
    if isinstance(obj, list):
        return [redact(x) for x in obj]
    return obj


# --------------------------------------------------------------------------
# API client
# --------------------------------------------------------------------------

class PDirectAPI:
    def __init__(self, base_url: str = BASE_URL, api_key: str = None,
                 private_key: str = None, session: str = None,
                 timeout: int = 30, verify: bool = True, verbose: bool = False):
        if requests is None:
            raise RuntimeError("Python 'requests' module niet gevonden")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.private_key = private_key
        self.session_token = session
        self.timeout = timeout
        self.verify = verify
        self.verbose = verbose
        self.http = requests.Session()

    # ---- interne request-uitvoering ----
    def _send(self, method: str, url: str, headers: dict, data=None,
              params=None, plain_request: bool = False, raw_body=None):
        if self.verbose:
            safe_headers = {k: (str(v)[:8] + "...[REDACTED]" if any(
                s in k.lower() for s in ("key", "token", "session", "auth")) and v else v)
                for k, v in headers.items()}
            print(f"[debug] {method} {url} headers={safe_headers} "
                  f"params={params} data={str(data)[:120] if data is not None else None}",
                  file=sys.stderr)
        kwargs = dict(headers=headers, params=params, timeout=self.timeout,
                      verify=self.verify)
        if raw_body is not None:
            kwargs["data"] = raw_body
        elif data is not None:
            if plain_request:
                kwargs["json"] = data
            else:
                kwargs["data"] = encrypt_hex(js_json(data), self.private_key)
        resp = self.http.request(method.upper(), url, **kwargs)
        if self.verbose:
            print(f"[debug] -> HTTP {resp.status_code} body={resp.text[:200]}",
                  file=sys.stderr)
        return resp

    def _auth_headers(self, include_session: bool = True) -> dict:
        if not self.api_key or not self.private_key:
            raise RuntimeError("API_KEY en PRIVATE_KEY nodig (eerst activeren of aanleveren)")
        h = {
            "API_KEY": self.api_key,
            "REQUEST_TOKEN": make_token(self.api_key, self.private_key),
        }
        if include_session and self.session_token:
            h["SESSION"] = self.session_token
        return h

    # ---- 1. QR-activatie ----
    def activate_qr(self, qr_string: str, device_data: dict = None) -> dict:
        """Activeer een nieuw device met de QR-string 'apiKey$tmpPrivateKey'.

        Geeft de ontsleutelde response terug en zet api_key/private_key/session
        op de client als ze aanwezig zijn in de response.
        """
        parts = qr_string.strip().split("$")
        if len(parts) != 2 or len(parts[0]) != 64 or len(parts[1]) != 64:
            raise ValueError("QR-formaat ongeldig; verwacht 64hex$64hex")
        api_key, tmp_private_key = parts
        if not (HEX_RE.match(api_key) and HEX_RE.match(tmp_private_key)):
            raise ValueError("QR-delen moeten hex zijn")

        if device_data is None:
            device_data = {
                "uniqueId": str(uuid.uuid4()).upper(),
                "brand": "unknown",
                "deviceType": "PHONE",
                "deviceId": "unknown",
                "deviceName": "unknown",
                "model": "unknown",
                "tablet": False,
                "osName": "Android",
                "osVersion": "unknown",
                "exception": None,
            }
        # Body is al door de app versleuteld met tmpPrivateKey; AuthClient
        # (encrypted=false) versleutelt niet nogmaals.
        body_hex = encrypt_hex(js_json(device_data), tmp_private_key)
        url = f"{self.base_url}/api_reg/v1/registration"
        resp = self._send("POST", url, headers={"API_KEY": api_key},
                          raw_body=body_hex)
        if resp.status_code >= 400:
            print("FOUT-respons activatie:", redact_safe(resp.text[:300]), file=sys.stderr)
            raise PDirectApiError(f"Activatie mislukt (HTTP {resp.status_code})",
                                  status_code=resp.status_code)
        text = (resp.text or "").strip()
        if looks_like_json(text):
            data = json.loads(text)
        elif looks_like_hex(text):
            raw = decrypt_hex(text, tmp_private_key)
            try:
                decoded = raw.decode("utf-8")
            except UnicodeDecodeError:
                decoded = None
            if decoded and looks_like_json(decoded):
                data = json.loads(decoded)
            elif decoded and HEX_RE.match(decoded) and len(decoded) in (32, 48, 64):
                # App: decrypt(data, tmpKey, false) -> WordArray.toString() = lowercase hex
                data = {"apiKey": api_key, "privateKey": decoded.lower()}
            else:
                # Server levert de 32-byte PRIVATE_KEY als rauwe bytes (app: .toString() -> hex)
                data = {"apiKey": api_key, "privateKey": raw.hex()}
        else:
            data = text
        if not isinstance(data, dict):
            raise RuntimeError(f"Onverwachte activatie-response: {data!r}")
        # Response bevat naar verwachting {apiKey, privateKey}; accepteer varianten.
        out_api = data.get("apiKey") or data.get("api_key") or data.get("API_KEY") or api_key
        out_priv = (data.get("privateKey") or data.get("private_key") or
                    data.get("PRIVATE_KEY") or data.get("privatekey"))
        if not out_priv:
            raise RuntimeError("Geen privateKey in activatie-response: " + repr(data))
        self.api_key = out_api
        self.private_key = out_priv
        self.session_token = data.get("session") or self.session_token
        return data

    # ---- 2a. PIN instellen na activatie (confirmActivationPin) ----
    def set_pin(self, pin: str) -> dict:
        """Zet de 5-cijferige pincode na QR-activatie.

        POST /api_reg/v1/status
        headers: API_KEY, REQUEST_TOKEN
        body: enc(JSON({"pinStatus": STATUS_OK ("2"), "pin": pin}), PRIVATE_KEY)
        """
        if not self.api_key or not self.private_key:
            raise RuntimeError("API_KEY en PRIVATE_KEY nodig om pincode te zetten")
        pin = str(pin)
        url = f"{self.base_url}/api_reg/v1/status"
        body = {"pinStatus": "2", "pin": pin}  # STATUS_OK == "2" (module 1641)
        resp = self._send("POST", url, headers=self._auth_headers(include_session=False),
                          data=body)
        data = parse_response(resp.text, self.private_key, "set-pin-response")
        if resp.status_code >= 400:
            data = decrypt_api_error(data, self.private_key)
            raise PDirectApiError(f"Pincode zetten mislukt (HTTP {resp.status_code}): {data}",
                                  status_code=resp.status_code)
        return data

    # ---- 2b. PIN-login ----
    def login_pin(self, pin: str) -> dict:
        if not self.api_key or not self.private_key:
            raise RuntimeError("API_KEY en PRIVATE_KEY nodig voor login")
        pin = str(pin)
        url = f"{self.base_url}/api_reg/v1/session"
        body = {"action": "logon", "pin": pin}
        resp = self._send("POST", url, headers=self._auth_headers(include_session=False),
                          data=body)
        data = parse_response(resp.text, self.private_key, "login-response")
        if resp.status_code >= 400:
            data = decrypt_api_error(data, self.private_key)
            raise PDirectApiError(f"Login mislukt (HTTP {resp.status_code}): {data}",
                                  status_code=resp.status_code)
        if isinstance(data, dict):
            sess = data.get("session") or data.get("SESSION")
            if sess:
                self.session_token = sess
        return data

    # ---- 3. Overige API-calls ----
    def call(self, method: str, path: str, base: str = "/api/v1", data=None,
             params=None, plain_request: bool = False, plain_response: bool = False,
             extra_headers: dict = None):
        """Generieke API-call.

        base: '/api/v1' (DataClient), '/salary/v1', '/upload/v1',
              '/api_maint/v1', '/api_reg/v1' (AuthEncryptedClient)
        path: pad zoals de app gebruikt, bijv. '/...' of '...'
        data: dict -> wordt met PRIVATE_KEY versleuteld (tenzij plain_request)
        """
        if not path.startswith("/"):
            path = "/" + path
        url = f"{self.base_url}{base}{path}"
        headers = self._auth_headers(include_session=True)
        if extra_headers:
            headers.update(extra_headers)
        # Conventie uit de app: de requestinterceptor versleutelt config.data
        # (JSON.stringify) met PRIVATE_KEY voor encrypted clients.
        resp = self._send(method, url, headers=headers, data=data, params=params,
                          plain_request=plain_request)
        if plain_response:
            result = resp.text
        else:
            result = parse_response(resp.text, self.private_key, "api-response")
        if resp.status_code >= 400:
            result = decrypt_api_error(result, self.private_key)
            raise PDirectApiError(f"API-fout HTTP {resp.status_code}: {result}",
                                  status_code=resp.status_code)
        return result

    def get(self, path, base="/api/v1", **kw):
        return self.call("GET", path, base=base, **kw)

    def post(self, path, data=None, base="/api/v1", **kw):
        return self.call("POST", path, base=base, data=data, **kw)

    def put(self, path, data=None, base="/api/v1", **kw):
        return self.call("PUT", path, base=base, data=data, **kw)

    def patch(self, path, data=None, base="/api/v1", **kw):
        return self.call("PATCH", path, base=base, data=data, **kw)

    def delete(self, path, base="/api/v1", **kw):
        return self.call("DELETE", path, base=base, **kw)


# --------------------------------------------------------------------------
# Credentials-bestand
# --------------------------------------------------------------------------

def load_creds(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_creds(path: str, api_key: str, private_key: str, session: str = None):
    obj = {"apiKey": api_key, "privateKey": private_key}
    if session:
        obj["session"] = session
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass


def client_from_args(args):
    api_key = getattr(args, "api_key", None)
    private_key = getattr(args, "private_key", None)
    session = getattr(args, "session", None)
    creds_path = getattr(args, "creds", None)
    if creds_path and os.path.exists(creds_path):
        c = load_creds(creds_path)
        api_key = api_key or c.get("apiKey") or c.get("API_KEY")
        private_key = private_key or c.get("privateKey") or c.get("PRIVATE_KEY")
        session = session or c.get("session") or c.get("SESSION")
    return PDirectAPI(
        base_url=getattr(args, "base_url", BASE_URL),
        api_key=api_key, private_key=private_key, session=session,
        timeout=getattr(args, "timeout", 30),
        verify=not getattr(args, "insecure", False),
        verbose=getattr(args, "verbose", False),
    )


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def cmd_selftest(args):
    key = "00" * 32
    pt = '{"action":"logon","pin":"12345"}'
    enc = encrypt_hex(pt, key)
    dec = decrypt_hex(enc, key).decode()
    assert dec == pt, (dec, pt)
    tok = make_token("AB" * 32, key)
    assert len(tok) >= 32 and HEX_RE.match(tok)
    print("selftest ok")
    print("voorbeeld token:", tok)


def cmd_activate(args):
    cli = client_from_args(args)
    dev = None
    if args.device_json:
        if os.path.exists(args.device_json):
            with open(args.device_json, encoding="utf-8") as f:
                dev = json.load(f)
        else:
            dev = json.loads(args.device_json)
    data = cli.activate_qr(args.qr, device_data=dev)
    print(json.dumps(redact(data), indent=2, ensure_ascii=False))
    if args.save:
        save_creds(args.save, cli.api_key, cli.private_key, cli.session_token)
        print("credentials opgeslagen in", args.save)
    if args.pin:
        pin_data = cli.set_pin(args.pin)
        print("set-pin-response:", json.dumps(redact(pin_data), indent=2, ensure_ascii=False))
        if args.save:
            save_creds(args.save, cli.api_key, cli.private_key, cli.session_token)
        login_data = cli.login_pin(args.pin)
        print(json.dumps(redact(login_data), indent=2, ensure_ascii=False))
        if args.save:
            save_creds(args.save, cli.api_key, cli.private_key, cli.session_token)


def cmd_set_pin(args):
    cli = client_from_args(args)
    data = cli.set_pin(args.pin)
    print(json.dumps(redact(data), indent=2, ensure_ascii=False))
    if args.save:
        save_creds(args.save, cli.api_key, cli.private_key, cli.session_token)
        print("credentials opgeslagen in", args.save)


def cmd_login(args):
    cli = client_from_args(args)
    data = cli.login_pin(args.pin)
    print(json.dumps(redact(data), indent=2, ensure_ascii=False))
    if args.save:
        save_creds(args.save, cli.api_key, cli.private_key, cli.session_token)
        print("credentials opgeslagen in", args.save)


def cmd_call(args):
    cli = client_from_args(args)
    data = None
    if args.data:
        data = json.loads(args.data)
    params = json.loads(args.params) if args.params else None
    result = cli.call(
        args.method, args.path, base=args.api_base, data=data, params=params,
        plain_request=args.plain_request, plain_response=args.plain_response,
        extra_headers=json.loads(args.headers) if args.headers else None,
    )
    if isinstance(result, (dict, list)):
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(result)


def cmd_form(args):
    """POST /api/v1/form met scenario/event/specialData (o.a. SEND/SAVE)."""
    cli = client_from_args(args)
    body = {"scenario": str(args.scenario).upper(), "event": str(args.event).upper()}
    if args.special_data:
        special = json.loads(args.special_data)
        if not isinstance(special, dict):
            raise ValueError("--special-data moet een JSON-object zijn")
        body["specialData"] = special
    result = cli.call("POST", "/form", base="/api/v1", data=body)
    if isinstance(result, (dict, list)):
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(result)


def cmd_auth(args):
    """Alles-in-één: (optioneel) QR-activatie + PIN-login + creds opslaan."""
    cli = client_from_args(args)
    if args.qr:
        dev = None
        if args.device_json:
            dev = json.load(open(args.device_json, encoding="utf-8"))
        a = cli.activate_qr(args.qr, device_data=dev)
        print("activatie-response:", json.dumps(redact(a), indent=2, ensure_ascii=False))
        if args.save:
            save_creds(args.save, cli.api_key, cli.private_key, cli.session_token)
            print("credentials opgeslagen in", args.save)
    if args.pin:
        if args.qr:
            s = cli.set_pin(args.pin)
            print("set-pin-response:", json.dumps(redact(s), indent=2, ensure_ascii=False))
        l = cli.login_pin(args.pin)
        print("login-response:", json.dumps(redact(l), indent=2, ensure_ascii=False))
    if args.save:
        save_creds(args.save, cli.api_key, cli.private_key, cli.session_token)
        print("credentials opgeslagen in", args.save)


def build_parser():
    p = argparse.ArgumentParser(description="P-Direkt App-Direkt API mini-client (eigen account/test)")
    p.add_argument("--base-url", default=BASE_URL)
    p.add_argument("--timeout", type=int, default=30)
    p.add_argument("--insecure", action="store_true", help="TLS-verificatie uit (alleen test)")
    p.add_argument("--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("selftest", help="crypto/token zelftest zonder netwerk")
    sp.set_defaults(func=cmd_selftest)

    sp = sub.add_parser("activate", help="QR-activatie uitvoeren")
    sp.add_argument("--qr", required=True, help="QR-string: apiKey$tmpPrivateKey")
    sp.add_argument("--device-json", help="JSON-file of inline JSON met deviceData-velden")
    sp.add_argument("--pin", help="optioneel: direct daarna PIN-login")
    sp.add_argument("--save", help="credentials opslaan (0600)")
    sp.set_defaults(func=cmd_activate)

    sp = sub.add_parser("set-pin", help="pincode zetten na activatie via /status")
    sp.add_argument("--creds", default="creds.json")
    sp.add_argument("--api-key")
    sp.add_argument("--private-key")
    sp.add_argument("--session")
    sp.add_argument("--pin", required=True)
    sp.add_argument("--save", help="credentials opslaan")
    sp.set_defaults(func=cmd_set_pin)

    sp = sub.add_parser("login", help="inloggen met PIN (vereist creds/API_KEY+PRIVATE_KEY)")
    sp.add_argument("--creds", help="pad naar creds.json")
    sp.add_argument("--api-key")
    sp.add_argument("--private-key")
    sp.add_argument("--session")
    sp.add_argument("--pin", required=True)
    sp.add_argument("--save", help="credentials (incl. session) opslaan")
    sp.set_defaults(func=cmd_login)

    sp = sub.add_parser("auth", help="combinatie: QR-activatie en/of PIN-login")
    sp.add_argument("--qr")
    sp.add_argument("--device-json")
    sp.add_argument("--creds")
    sp.add_argument("--api-key")
    sp.add_argument("--private-key")
    sp.add_argument("--session")
    sp.add_argument("--pin")
    sp.add_argument("--save", default="creds.json")
    sp.set_defaults(func=cmd_auth)

    sp = sub.add_parser("call", help="geauthenticeerde API-call")
    sp.add_argument("--creds", default="creds.json")
    sp.add_argument("--api-key")
    sp.add_argument("--private-key")
    sp.add_argument("--session")
    sp.add_argument("--method", default="GET")
    sp.add_argument("--path", required=True)
    sp.add_argument("--api-base", default="/api/v1",
                    help="/api/v1 (data), /salary/v1, /upload/v1, /api_maint/v1, /api_reg/v1")
    sp.add_argument("--data", help="JSON-string voor requestbody (wordt versleuteld)")
    sp.add_argument("--params", help="JSON-string voor query-parameters")
    sp.add_argument("--headers", help="extra headers als JSON-string")
    sp.add_argument("--plain-request", action="store_true",
                    help="stuur body als plaintext JSON (niet versleutelen)")
    sp.add_argument("--plain-response", action="store_true",
                    help="response niet ontsleutelen/parsen, print ruwe tekst")
    sp.set_defaults(func=cmd_call)

    sp = sub.add_parser("form", help="POST /api/v1/form (scenario/event/specialData)")
    sp.add_argument("--creds", default="creds.json")
    sp.add_argument("--api-key")
    sp.add_argument("--private-key")
    sp.add_argument("--session")
    sp.add_argument("--scenario", required=True,
                    help="bijv. IKB, YWGV, YOV4, YZVF, YHYB, TRAJECT, YRBV, YZSV, YAGV, YGUK")
    sp.add_argument("--event", required=True,
                    help="bijv. INIT, RUNNING, CHECK, SAVE, SEND")
    sp.add_argument("--special-data", help="JSON-object met formuliervelden")
    sp.set_defaults(func=cmd_form)
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except Exception as exc:
        print("FOUT:", exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
