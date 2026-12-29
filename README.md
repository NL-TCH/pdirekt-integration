# P-Direkt integratie (onofficieel)

Een onofficiële Python-client voor de mobiele API van **App-Direkt (P-Direkt)**,
plus een lokale brug voor **Home Assistant** en een **MCP-server** waarmee je
AI-assistenten vragen kunt laten beantwoorden over je eigen P-Direkt-gegevens.
Bijvoorbeeld:

- "Hoeveel verlofuren heb ik nog?"
- " Hoeveel dagen tot mijn volgende salarisbetaling?"
- "Wanneer heb ik mijn volgende verlof?"
- Een Home Assistant-sensor voor resterend verlof en dagen tot salaris.

Deze repository is bedoeld voor **persoonlijk gebruik met je eigen account en
eigen apparaat**.

> **Belangrijk:** dit is een onofficiële, niet door P-Direkt of het ministerie
> van BZK goedgekeurde integratie. De API kan zonder aankondiging veranderen,
> waardoor onderdelen kunnen stoppen met werken. Gebruik op eigen risico.

## Inhoud

- [Waarschuwingen en privacy](#waarschuwingen-en-privacy)
- [Wat heb je nodig?](#wat-heb-je-nodig)
- [Installatie](#installatie)
- [Eenmalig activeren en inloggen](#eenmalig-activeren-en-inloggen)
- [Op de commandoregel gebruiken](#op-de-commandoregel-gebruiken)
- [Home Assistant](#home-assistant)
- [AI-assistent via MCP](#ai-assistent-via-mcp)
- [Beschikbare gegevens en endpoints](#beschikbare-gegevens-en-endpoints)
- [Problemen oplossen](#problemen-oplossen)
- [Projectstructuur](#projectstructuur)
- [Veiligheid en verantwoording](#veiligheid-en-verantwoording)

## Waarschuwingen en privacy

- **De QR-string is gevoelig.** Wie de QR-string tijdens de geldigheidsduur
  heeft, kan je P-Direkt-account activeren. Deel hem nooit, ook niet in een
  screenshot of chat. De QR is eenmalig en tijdgebonden.
- **`creds.json` is je sleutel tot je account.** Bewaar hem veilig
  (standaard 0600-rechten), commit hem nooit en plak hem nooit in een issue.
  `.gitignore` sluit `creds*.json` al uit.
- **PIN-blokkade:** probeer niet herhaaldelijk een verkeerde PIN. Dat kan je
  device/account blokkeren. Gebruik je eigen PIN en controleer hem eerst.
- **Alleen je eigen account.** Gebruik deze code niet voor accounts van
  anderen.
- **AI en cloud:** als je de MCP-server aan een cloud-AI koppelt, worden
  antwoorden van de API naar die AI-provider gestuurd. Standaard maskeert de
  MCP-server gevoelige velden (RIN, IBAN, telefoon, e-mail, adres,
  geboortedatum), maar niet alle velden zijn te maskeren. Gebruik
  `include_sensitive=false` (de standaard) en deel alleen wat nodig is. Wil je
  niets naar de cloud sturen, gebruik dan een lokaal AI-model of de CLI.
- **Alleen lezen:** de MCP-server en Home Assistant-brug bieden uitsluitend
  read-only endpoints aan. De CLI kan technisch meer, maar wijzigingen zijn
  voor eigen risico.
- **Geen internetblootstelling:** zet `ha_bridge.py` nooit rechtstreeks op
  internet. Standaard luistert hij alleen op `127.0.0.1`.

## Wat heb je nodig?

- Python 3.9 of nieuwer.
- Een P-Direkt-account dat je via de app/het activatieproces aan een toestel
  kunt koppelen (QR-string en PIN).
- Optioneel: `cryptography` en `requests` (aanbevolen, zie
  `requirements.txt`). Zonder `cryptography` gebruikt de client de
  `openssl`-commandoregel; zonder `requests` de Python-standaardbibliotheek.
- Voor Home Assistant: een draaiende Home Assistant-installatie.
- Voor AI: een MCP-client zoals Claude Desktop, Claude Code of een andere
  MCP-compatibele applicatie.

## Installatie

```bash
git clone https://github.com/<jouw-account>/pdirekt-integration.git
cd pdirekt-integration

python3 -m venv .venv
source .venv/bin/activate          # macOS/Linux
# .venv\Scripts\activate           # Windows

pip install -r requirements.txt
```

Controleer of de crypto/token-logica werkt zonder netwerk:

```bash
python3 pdirekt_api.py selftest
```

Je ziet `selftest ok` en een voorbeeldtoken.

## Eenmalig activeren en inloggen

De QR-string heeft het formaat `apiKey$tmpPrivateKey` (twee lange
hex-strings, gescheiden door `$`). Je vindt hem in het activatieproces van
P-Direkt. **Kopieer hem niet naar notities of git.**

### Eerste keer: QR activeren, PIN zetten en inloggen

```bash
python3 pdirekt_api.py auth \
  --qr 'APIKEY$TMPKEY' \
  --pin 12345 \
  --save creds.json
```

Vervang `APIKEY$TMPKEY` door je eigen QR-string en `12345` door je eigen
5-cijferige PIN. Dit doet achter elkaar:

1. QR-activatie (`POST /api_reg/v1/registration`).
2. PIN zetten (`POST /api_reg/v1/status`).
3. Inloggen met PIN (`POST /api_reg/v1/session`).
4. Credentials opslaan in `creds.json` met rechten `0600`.

De QR is eenmalig. Bewaar `creds.json` daarna veilig.

### Later opnieuw inloggen (sessie verlopen)

Je hebt geen nieuwe QR nodig; gebruik de bestaande `creds.json` en je PIN:

```bash
python3 pdirekt_api.py auth \
  --creds creds.json \
  --pin 12345 \
  --save creds.json
```

> Let op: gebruik je `--qr` opnieuw terwijl de QR al verbruikt is, dan geeft
> de server een foutmelding (`QR_CODE_USED` / `EXPIRED`). Gebruik in dat geval
> de inlog-opdracht hierboven.

### Even testen

```bash
python3 pdirekt_api.py call --creds creds.json --path /leaveBalanceTotal
```

Je krijgt JSON terug, bijvoorbeeld met je resterende verlofuren en weken.

> De uitvoer kan persoonlijke gegevens bevatten. Plak die niet in issues,
> chatberichten of screenshots.

## Op de commandoregel gebruiken

Alle read-only voorbeelden (de `--api-base` is standaard `/api/v1`):

```bash
# Resterend verlof totaal (uren/weken)
python3 pdirekt_api.py call --creds creds.json --path /leaveBalanceTotal

# Verlofsoorten met recht/restant/vervaldatum
python3 pdirekt_api.py call --creds creds.json --path /leaveBalance

# Dagen tot volgende salarisbetaling
python3 pdirekt_api.py call --creds creds.json --path /nextPay

# Eerstvolgende geplande afwezigheid/verlof
python3 pdirekt_api.py call --creds creds.json --path /nextLeave

# Bevallingsverlofdagen
python3 pdirekt_api.py call --creds creds.json --path /bevallingsverlof

# Personeelskaart (bevat persoonsgegevens!)
python3 pdirekt_api.py call --creds creds.json --path /employee

# Functie/organisatie
python3 pdirekt_api.py call --creds creds.json --path /employeeJob

# Opleidingen
python3 pdirekt_api.py call --creds creds.json --path /employeeStudy

# Autorisaties/processen
python3 pdirekt_api.py call --creds creds.json --path /authorisation

# Salarisoverzicht
python3 pdirekt_api.py call --creds creds.json --api-base /salary/v1 --path /overview

# Onderhoudsstatus
python3 pdirekt_api.py call --creds creds.json --api-base /api_maint/v1 --path /status/status
```

Algemene opties (vóór het subcommando):

```bash
python3 pdirekt_api.py --verbose call --creds creds.json --path /nextPay
```

`--verbose` toont headers met gemaskeerde geheimen. Gebruik `--insecure`
alleen voor lokaal testen; laat TLS-verificatie normaal aan.

## Home Assistant

Home Assistant kan zelf geen AES-token en versleutelde requestbody's maken.
Daarom draait er een kleine lokale Python-brug die de credentials beheert en
simpele JSON-endpoints aanbiedt.

### 1. Start de brug

```bash
python3 ha_bridge.py --creds creds.json --host 127.0.0.1 --port 8765
```

Test hem in een andere terminal:

```bash
curl http://127.0.0.1:8765/health
curl http://127.0.0.1:8765/pdirekt/leave_balance_total
```

De brug cachet antwoorden standaard 60 seconden (`--cache-ttl`). Handig als
Home Assistant meerdere sensoren uit dezelfde resource leest.

#### Als achtergronddienst (systemd, Linux)

Er staat een voorbeeld in
[`examples/systemd/pdirekt-bridge.service`](examples/systemd/pdirekt-bridge.service).
Pas de paden aan, kopieer naar `~/.config/systemd/user/` of
`/etc/systemd/system/`, en start:

```bash
systemctl --user daemon-reload
systemctl --user enable --now pdirekt-bridge
```

### 2. Voeg sensoren toe aan Home Assistant

Neem de inhoud van
[`examples/homeassistant/configuration.yaml`](examples/homeassistant/configuration.yaml)
over in je `configuration.yaml`. Heb je al een `rest:` of `binary_sensor:`-blok,
voeg dan alleen de lijstitems toe onder de bestaande sleutel.

Herstart Home Assistant of herlaad de YAML-configuratie. Je krijgt onder meer:

- `sensor.p_direkt_verlof_resterend_uren`
- `sensor.p_direkt_verlof_resterend_weken`
- `sensor.p_direkt_dagen_tot_salaris`
- `sensor.p_direkt_dagen_tot_volgend_verlof`
- `sensor.p_direkt_bevallingsverlof`
- `binary_sensor.p_direkt_onderhoud_actief`

### Als Home Assistant in Docker draait

`127.0.0.1` binnen een Docker-container is niet je host. Kies één van:

- Draai Home Assistant met `network_mode: host`, of
- start de brug op het host-IP met `--host 0.0.0.0` (alleen in je eigen,
  vertrouwde LAN) en gebruik in de YAML dat host-IP.

Gebruik in het laatste geval altijd een token:

```bash
python3 ha_bridge.py --creds creds.json --host 0.0.0.0 --token 'kies-een-lang-geheim'
```

Zet het token in Home Assistant onder `secrets.yaml` als
`pdirekt_bridge_token: ...` en voeg aan elke REST-resource toe:

```yaml
    headers:
      X-Auth-Token: !secret pdirekt_bridge_token
```

### Beschikbare bridge-endpoints

| Endpoint | Wat het teruggeeft |
|---|---|
| `/health` | `{"status": "ok"}` |
| `/pdirekt/leave_balance_total` | `hours`, `weeks`, `showWeeks` |
| `/pdirekt/leave_balance` | lijst met verlofsoorten |
| `/pdirekt/next_pay` | `dagen` tot salaris |
| `/pdirekt/next_leave` | `futureLeave`, `days`, `image` |
| `/pdirekt/bevallingsverlof` | `dagen` |
| `/pdirekt/employee` | personeelskaart (optioneel `?sensitive=1`) |
| `/pdirekt/employee_job` | functie/organisatie (optioneel `?sensitive=1`) |
| `/pdirekt/employee_study` | opleidingen |
| `/pdirekt/authorisation` | autorisaties/processen |
| `/pdirekt/salary_overview` | beschikbare salarisdocumenten |
| `/pdirekt/maintenance` | onderhoudsstatus |
| `/pdirekt/registration_status` | registratiestatus (`"2"` = OK) |

Standaard maskeert de brug gevoelige velden in `/pdirekt/employee` en
`/pdirekt/employee_job`. Met `?sensitive=1` krijg je de ruwe waarden.

## AI-assistent via MCP

`mcp_server.py` is een MCP-server (stdio) met read-only tools. Een
MCP-client kan daarmee bijvoorbeeld vragen beantwoorden als "Hoeveel verlof
heb ik nog?" of "Wanneer krijg ik salaris?".

### Claude Desktop

1. Open of maak het configuratiebestand:
   - macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
   - Windows: `%APPDATA%\Claude\claude_desktop_config.json`
   - Linux: `~/.config/Claude/claude_desktop_config.json`
2. Neem de inhoud over van
   [`examples/claude_desktop_config.json`](examples/claude_desktop_config.json)
   en pas de paden aan naar jouw absolute paden.
3. Herstart Claude Desktop. Je zou `pdirekt` als MCP-server moeten zien.
4. Stel een vraag, bijvoorbeeld: *"Hoeveel verlofuren heb ik nog en wanneer
   krijg ik mijn volgende salaris?"*

> Op Windows gebruik je vaak `"command": "python"` of het volledige pad naar
> `python.exe`. Gebruik absolute paden; relatieve paden werken niet betrouwbaar
> in MCP-configuraties.

### Claude Code (CLI)

```bash
claude mcp add pdirekt \
  --env PDIREKT_CREDS=/pad/naar/creds.json \
  -- python3 /pad/naar/pdirekt-integration/mcp_server.py
```

Of gebruik een MCP-configuratiebestand van je client met dezelfde `command`,
`args` en `env` als in het Claude Desktop-voorbeeld.

### Tools

| Tool | Omschrijving |
|---|---|
| `get_leave_balance_total` | Totaal resterend verlof (uren/weken) |
| `get_leave_balance` | Verlofsoorten met recht/restant/vervaldatum |
| `get_next_pay` | Dagen tot volgende salarisbetaling |
| `get_next_leave` | Eerstvolgende geplande afwezigheid/verlof |
| `get_bevallingsverlof` | Bevallingsverlofdagen |
| `get_employee` | Personeelskaart |
| `get_employee_job` | Functie/organisatie/contract |
| `get_employee_study` | Opleidingen |
| `get_authorisation` | Autorisaties/processen |
| `get_salary_overview` | Salarisoverzicht |
| `get_maintenance_status` | Onderhoudsstatus |
| `get_registration_status` | Registratiestatus |
| `form_readonly` | Read-only formulieractie (bijv. `IKB`/`INIT`) |
| `api_get` | Overige read-only GET op de API |

Standaard worden gevoelige persoonsgegevens in alle tool-resultaten gemaskeerd
met `"[verborgen]"`. Wil je dat een AI wél echte persoonsgegevens ziet, geef
dan expliciet `include_sensitive: true` mee. Doe dat alleen als je de
AI-provider vertrouwt.

### Handmatig testen zonder AI-client

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' \
  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"get_leave_balance_total","arguments":{}}}' \
| PDIREKT_CREDS=/pad/naar/creds.json python3 mcp_server.py
```

De server schrijft alleen JSON-RPC-antwoorden naar stdout.

## Beschikbare gegevens en endpoints

Alle onderstaande endpoints zijn read-only gecontroleerd. Responsevelden zijn
onder voorbehoud; P-Direkt kan ze wijzigen.

| Base | Pad | Inhoud |
|---|---|---|
| `/api/v1` | `/employee` | Personeelskaart: werk, persoonlijk, adres, telefoon, bank, noodcontact, burgerlijke staat |
| `/api/v1` | `/employeeName` | Naamgegevens |
| `/api/v1` | `/employeeJob` | Functie, organisatie, contract, zakelijke contactgegevens |
| `/api/v1` | `/employeeStudy` | Opleidingen |
| `/api/v1` | `/authorisation` | Processen waarvoor je geautoriseerd bent |
| `/api/v1` | `/nextPay` | `dagen` tot volgende salaris |
| `/api/v1` | `/nextLeave` | `futureLeave`, `days`, `image` |
| `/api/v1` | `/bevallingsverlof` | `dagen` bevallingsverlof |
| `/api/v1` | `/leaveBalance` | Verlofsoorten (recht, restant, overdracht, vervaldatum) |
| `/api/v1` | `/leaveBalanceTotal` | `hours`, `weeks`, `showWeeks` |
| `/api/v1` | `/form` (POST) | Formulieracties met `scenario` en `event` |
| `/salary/v1` | `/overview` | `salaryDocuments`, `complete` |
| `/api_maint/v1` | `/status/status` | Onderhoudsstatus |
| `/api_reg/v1` | `/registrationStatus` | Registratiestatus (`"2"` = STATUS_OK) |

Voor `/api/v1/form` zijn onder meer deze read-only scenario's gecontroleerd:
`IKB`, `YWGV`, `YOV4`, `YZVF`, `YHYB`, `TRAJECT`. Ondersteunde read-only
events zijn `INIT`, `RUNNING`, `GET_PREFIXES`, `GET_PATTERN`, `CALCULATE`,
`CALCULATE_DISTANCE`, `CHECK_POSTCODE`, `CHECK_OSV_WWV` en `CHECK`.
Scenario's zoals `YZSV` en `YGUK` geven op dit account een
autorisatiefout; dat is server-side zo ingesteld.

Meer technische details over het protocol (headers, versleuteling, Token)
staan in [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

## Problemen oplossen

**`Credentials niet gevonden`**
Zorg dat `creds.json` bestaat en dat `PDIREKT_CREDS` (voor MCP) of `--creds`
(voor CLI/bridge) naar het juiste pad wijst. Maak eerst creds aan met de
`auth`-opdracht.

**`API-fout HTTP 401/403` of lege/verlopen sessie**
Log opnieuw in met je PIN:

```bash
python3 pdirekt_api.py auth --creds creds.json --pin 12345 --save creds.json
```

Herstart daarna `ha_bridge.py` of je MCP-client zodat de nieuwe sessie geladen
wordt.

**`QR_CODE_USED` / `QR_EXPIRED`**
De QR is eenmalig en tijdgebonden. Vraag een nieuwe QR aan via het officiële
P-Direkt-proces. Was het device al geactiveerd en heb je `creds.json`, gebruik
dan alleen de inlog-opdracht zonder `--qr`.

**Home Assistant kan de bridge niet bereiken**
Draait Home Assistant in Docker of op een andere machine? Zie de Docker-sectie
hierboven. Controleer ook of de bridge draait en of poort 8765 niet door een
firewall wordt geblokkeerd.

**Home Assistant toont `unknown`**
Controleer handmatig met `curl http://127.0.0.1:8765/pdirekt/...`. Krijg je
een foutmelding, probeer dan opnieuw in te loggen (sessie verlopen).

**Verkeerde PIN / geblokkeerd**
Stop met proberen en gebruik het officiële P-Direkt-kanaal om de blokkade op
te heffen. Herhaald proberen kan de blokkade verlengen.

**MCP-server verschijnt niet in Claude Desktop**
Gebruik absolute paden in `claude_desktop_config.json`, controleer of
`python3` bestaat en of `creds.json` leesbaar is voor je gebruikersaccount.
Herstart Claude Desktop na wijzigingen.

## Projectstructuur

```text
pdirekt-integration/
├── pdirekt_api.py                 # client + CLI (auth, set-pin, login, call)
├── ha_bridge.py                   # lokale read-only HTTP-brug voor Home Assistant
├── mcp_server.py                  # MCP-server (stdio) voor AI-clients
├── requirements.txt
├── README.md
├── SECURITY.md
├── LICENSE
├── docs/
│   └── PROTOCOL.md                # technische protocolbeschrijving
└── examples/
    ├── claude_desktop_config.json # voorbeeld MCP-configuratie
    ├── homeassistant/
    │   └── configuration.yaml     # REST-sensoren
    └── systemd/
        └── pdirekt-bridge.service # achtergronddienst (Linux)
```

## Veiligheid en verantwoording

- Deze repository is **onofficieel** en niet gelieerd aan P-Direkt of het
  ministerie van BZK.
- Gebruik alleen met je eigen account en eigen apparaat.
- Meld kwetsbaarheden in deze repository via een privé security-advisory; meld
  kwetsbaarheden in P-Direkt zelf via het officiële responsible-disclosure-
  proces. Zie [`SECURITY.md`](SECURITY.md).
- De client gebruikt dezelfde versleuteling als de app (AES-CBC met PKCS7).
  Dat is een eigenschap van het protocol van de app, niet een ontwerpkeuze van
  deze repository. Zie `docs/PROTOCOL.md` voor details en beperkingen.
- Licentie: MIT, zie [`LICENSE`](LICENSE).
