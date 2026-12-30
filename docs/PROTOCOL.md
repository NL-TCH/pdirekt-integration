# Protocolbeschrijving (onofficieel)

Deze beschrijving is bedoeld voor onderhoud aan `pdirekt_api.py`. Hij is
afgeleid van het gedrag van de App-Direkt-client en kan afwijken zodra
P-Direkt de app of API wijzigt. Er staan geen echte sleutels of credentials in
dit document.

## Basis

- Basis-URL: `https://api.p-direkt.nl:443`
- Clientspecifieke paden:
  - `/api/v1` — gegevens (DataClient)
  - `/salary/v1` — salaris (SalaryClient)
  - `/api_maint/v1` — onderhoud (MaintenanceClient)
  - `/api_reg/v1` — registratie/authenticatie
  - `/upload/v1` — uploads (niet gebruikt in de standaard read-only integratie)
- Transport: HTTPS. De app gebruikt geen certificate pinning; de Python-client
  gebruikt gewone TLS-verificatie.

## Versleuteling

Request- en responsebody's gebruiken AES-CBC met PKCS7-padding, compatibel
met crypto-js zoals de app dat doet.

- De sleutel is een hex-string van 32 bytes (64 hex-tekens) en wordt als
  bytes gebruikt (`PRIVATE_KEY`).
- De IV is 16 willekeurige bytes.
- Versleutelde waarde op de draad: **uppercase hex** van `IV || ciphertext`.
- Response kan plaintext JSON zijn of een hex-string die met `PRIVATE_KEY`
  ontsleuteld moet worden en daarna als JSON (of als ruwe bytes) gelezen
  wordt.
- Foutresponses kunnen een versleuteld `message`-veld bevatten; de client
  ontsleutelt dat met `PRIVATE_KEY`.

`REQUEST_TOKEN` wordt per request opnieuw gemaakt:

```text
plaintext = str(int(time.time() * 1000))[:10] + "$" + API_KEY
token     = uppercase_hex(AES_CBC_PKCS7(plaintext, key = PRIVATE_KEY))
```

`str(int(time.time()*1000))[:10]` is het aantal seconden sinds de epoch als
10 cijfers.

## Headers

| Header | Wanneer | Waarde |
|---|---|---|
| `API_KEY` | registratie en alle geauthenticeerde calls | eerste deel van de QR-string |
| `REQUEST_TOKEN` | na QR-activatie | zie hierboven |
| `SESSION` | na PIN-login | sessietoken uit loginresponse |

## Activeren (QR)

De QR-string heeft het formaat `apiKey$tmpPrivateKey`, beide 64 hex-tekens
(32 bytes).

1. Bouw een `deviceData`-object met onder meer `uniqueId`, `brand`,
   `deviceType`, `deviceId`, `deviceName`, `model`, `tablet`, `osName`,
   `osVersion` en `exception`. De client vult onbekende velden met veilige
   standaardwaarden en een willekeurige UUID voor `uniqueId`.
2. Versleutel `JSON.stringify(deviceData)` met `tmpPrivateKey` als AES-sleutel.
3. `POST /api_reg/v1/registration` met header `API_KEY: <apiKey>` en de
   versleutelde body.
4. De response is een hex-string. Ontsleutel met `tmpPrivateKey`; de
   resulterende 32 bytes zijn de nieuwe `PRIVATE_KEY` (hex, lowercase).
   `API_KEY` blijft het eerste deel van de QR.
   (De client ondersteunt ook een variant waarin de response JSON met
   `apiKey`/`privateKey` is.)

De QR is eenmalig en tijdgebonden. Veelvoorkomende statussen zijn
`QR_CODE_USED`, `QR_EXPIRED`, `QR_NOT_RECOGNIZED`.

## PIN zetten

Na activatie, als er nog geen PIN op het device staat:

```text
POST /api_reg/v1/status
headers: API_KEY, REQUEST_TOKEN
body (versleuteld): {"pinStatus": "2", "pin": "<5 cijfers>"}
```

`"2"` betekent `STATUS_OK`. Deze stap hoort alleen bij de eerste activatie;
bij een bestaand device is de PIN al gezet.

## Inloggen met PIN

```text
POST /api_reg/v1/session
headers: API_KEY, REQUEST_TOKEN
body (versleuteld): {"action": "logon", "pin": "<5 cijfers>"}
```

Response bevat onder meer `session` en `expires`. De `session` wordt bij
volgende requests als `SESSION`-header meegestuurd.

Let op: `/api_reg/v1/auth/pin` bestaat niet als API-route (dat is een
schermroute in de app). Gebruik `/api_reg/v1/session`.

## Read-only endpoints

De client roept deze endpoints aan met `GET` (behalve `/form`, dat `POST`
gebruikt):

| Base | Pad | Response (samengevat) |
|---|---|---|
| `/api/v1` | `/employee` | object met werk-, persoons-, adres-, telefoon-, bank-, noodcontact- en huwelijksgegevens |
| `/api/v1` | `/employeeName` | naamobject |
| `/api/v1` | `/employeeJob` | functie/organisatie/contract |
| `/api/v1` | `/employeeStudy` | opleidingen |
| `/api/v1` | `/authorisation` | processen/autorisaties |
| `/api/v1` | `/nextPay` | `{"dagen": <int>}` |
| `/api/v1` | `/nextLeave` | `{"futureLeave": <bool>, "image": <str>, "days": <int>}` |
| `/api/v1` | `/bevallingsverlof` | `{"dagen": <int>}` |
| `/api/v1` | `/leaveBalance` | lijst met `deductBegin`, `deductEnd`, `timeType`, `timeTypeText`, `entitlement`, `remaining`, `transferable`, `transferDatum` |
| `/api/v1` | `/leaveBalanceTotal` | `{"hours": <float>, "weeks": <float>, "showWeeks": <bool>}` |
| `/api/v1` | `/form` (POST) | formulierspecifieke JSON |
| `/salary/v1` | `/overview` | `{"salaryDocuments": [...], "complete": <bool>}` |
| `/api_maint/v1` | `/status/status` | `actiefOnderhoud`, `meldingOnderhoud`, `actiefGeplandOnderhoud`, `meldingGeplandOnderhoud` |
| `/api_reg/v1` | `/registrationStatus` | statuscode als string, `"2"` = `STATUS_OK` |

### Formulier-endpoint

```text
POST /api/v1/form
body: {"scenario": "<SCENARIO>", "event": "<EVENT>", "specialData": {...}}
```

`specialData` is optioneel en kan per scenario verschillen. Voorbeelden van
scenario's: `IKB`, `YWGV`, `YOV4`, `YZVF`, `YHYB`, `TRAJECT`, `YAGV`, `YRBV`,
`YZSV`, `YGUK`.

Read-only events die in de praktijk werken: `INIT`, `RUNNING`,
`GET_PREFIXES`, `GET_PATTERN`, `CALCULATE`, `CALCULATE_DISTANCE`,
`CHECK_POSTCODE`, `CHECK_OSV_WWV`, `CHECK`. Schrijvende events zoals `SAVE`
en `SEND` kunnen wijzigingen doorvoeren en zijn alleen beschikbaar via de
expliciete schrijf-opties (CLI `form`, HA-services, MCP met
`PDIREKT_ALLOW_WRITE=1`, of bridge met `--allow-write --token`).

Server-side autorisatie kan per scenario verschillen. Zo gaven `YZSV` en
`YGUK` op het geteste account een autorisatiefout, terwijl `IKB`, `YWGV`,
`YOV4`, `YZVF`, `YHYB` en `TRAJECT` read-only acties wel werkten.

## Verlof endpoints

Naast `/form` gebruikt de app aparte endpoints voor gewoon verlof:

- `GET /api/v1/leave` — lijst van verlofregistraties met `requestId`,
  `leaveKey`, `status` (bijv. `POSTED`), `absenceType`, `absenceText`,
  `startDate`, `endDate`, `durationHours`, `operation`, `actionModify`,
  `actionDelete`, `specialLeave`, `related`.
- `GET /api/v1/leaveTypes/<JJJJ-MM-DD>` — beschikbare verlofsoorten op die
  datum, met `absenceType`, `absenceText`, `remaining`, `special`, `details`.
  Een datum is verplicht; alleen een jaar of maand geeft een API-fout.
- `POST /api/v1/leave` — verlof controleren of registreren:

  ```json
  {
    "startDate": "2027-01-04",
    "endDate": "2027-01-04",
    "absenceType": "0110",
    "hours": 8.0,
    "checkOnly": true
  }
  ```

  Met `checkOnly: true` controleert de server alleen (droog) en slaat niets
  op; de-response bevat `leave`, `balance` (`remainingBefore`,
  `remainingAfter`, `deducted`) en `message`. Met `checkOnly: false` wordt de
  registratie daadwerkelijk aangemaakt.

- `POST /api/v1/leaveChange` — bestaande registratie wijzigen. Body:

  ```json
  {
    "startDateOld": "2026-01-12",
    "endDateOld": "2026-01-12",
    "absenceTypeOld": "0110",
    "hoursOld": 4.0,
    "startDate": "2026-01-13",
    "endDate": "2026-01-13",
    "absenceType": "0110",
    "hours": 4.0,
    "checkOnly": true
  }
  ```

  Ook hier is `checkOnly: true` een droog-run; de-response kan naast `leave`,
  `balance` en `message` ook `schedule` bevatten.

- `POST /api/v1/leaveDelete/<requestId>/<status>` — bestaande registratie
  verwijderen. De app gebruikt hiervoor `POST` (niet `DELETE`) met het
  `requestId` en de `status` (meestal `POSTED`) uit `GET /leave`.

In de Home Assistant-integratie zijn deze acties beschikbaar als services
`pdirekt.register_leave`, `pdirekt.change_leave` en `pdirekt.delete_leave`;
de MCP-server heeft hiervoor tools achter `PDIREKT_ALLOW_WRITE=1`.

## Personeelsgegevens wijzigen

De app gebruikt deze endpoints (alle POST/DELETE op `/api/v1`, bodies worden
met `PRIVATE_KEY` versleuteld):

- `POST /burgerstaatSubmit` — `{startdatum, code, datum_burger_staat}`
  (`startdatum` is de `startdate` uit `GET /employee` → `personal`; datum als
  `JJJJMMDD`).
- `POST /employeeNameSubmit` — `{nickname, prefix2, partnername, title,
  title2, nameformat}`.
- `POST /employeeIbanSubmit` — `{iban, startdate}` (`startdate` als
  `JJJJMMDD`).
- `DELETE /employeeIbanSubmit` — body `{"data": {"startdate": "JJJJ-MM-DD"}}`.
- `POST /employeePrivatePhoneSubmit` — `{phonePrivate}`.
- `POST /employeeBusinessPhoneSubmit` — `{phoneBusiness}`.
- `POST /employeeAddressSubmit` — `{startdate, postcode, residence, houseNo,
  houseNoAddition, street}` (`startdate` als `JJJJMMDD`).
- `DELETE /employeeAddressSubmit` — body
  `{"data": {"startdate": "JJJJ-MM-DD"}}`.
- `POST /noodcontactSubmit` — `{contactpersoon, telefoon, postcode,
  huisnummer, toevoeging, straat, woonplaats, begindatum}` en optioneel
  `einddatum` (datums als `JJJJMMDD`).
- `POST /noodcontact/<seqnr>/<startdate>/<enddate>` — noodcontact
  verwijderen (datums zoals in `GET /employee` → `personal.emergencyContact`).
- `POST /postadresSubmit` — `{postcode, huisnummer, toevoeging, straat,
  woonplaats, ingangsdatum: [JJJJ-MM-DD], begindatum: JJJJMMDD}`.
- `DELETE /postadres/<startdate>/<einddatum>` — postadres beëindigen.

De Home Assistant-integratie wikkelt deze in de services
`pdirekt.update_*`, `pdirekt.delete_*`, `pdirekt.add_*`; zie
`docs/HOMEASSISTANT.md`.

## Formulieracties (schrijven)

`POST /api/v1/form` gebruikt steeds `{scenario, event, specialData?}`. Uit
de app afgeleide schrijfacties:

- `YWGV` — `INIT`/`RUNNING` lezen; indienen met
  `{scenario:"YWGV", mode:"CREATE", event:"SEND", specialData:{"comments": "...", "additionalNeeded": false}}`.
- `TRAJECT` — `INIT`, `CHECK_POSTCODE`, `CALCULATE_DISTANCE` lezen;
  opslaan met `{scenario:"TRAJECT", event:"SAVE", specialData:{soort, naam, soortReis, soortVergoeding, routes, redenenHogeVergoeding, redenHogeVergoedingTekst}}`.
- `IKB` — `INIT` geeft budget/opbouw/uitgaven/productconfig. Acties lopen via
  `{scenario:"IKB", event:"CHECK"|"SEND", specialData:{...}}` (bijv. `actie`,
  `maand`, `product`, `bedrag`, optioneel `periodeVan`/`periodeTm`).
  IKB-producten met bestandsbijlagen gebruiken daarnaast `UploadClient`
  (`POST /upload/v1/document`), wat nog niet in de integratie zit.
- `YHYB` — hybride werken; `GET_PATTERN`, `RUNNING`, `SAVE_PATTERN`,
  `INIT` lezen en `SEND` met `specialData:{home, trajecten}`.
- Bijzonder verlof — scenario's `YOV4` (ouderschapsverlof), `YZVF`
  (zorgverlof), `YAGV` (aanvullend geboorteverlof), `YRBV`
  (bevallingsdatum), `YZSV` (zwangerschapsverlof), `YBGV`, `YASO`; events
  `INIT`/`RUNNING`/`CHECK`/`CALCULATE`/`GET_PREFIXES`/`CHECK_OSV_WWV` en
  `SEND` (met scenario-specifieke `specialData`).
- `YGUK` — IKB-uren aankopen; `INIT`/`CHECK`/`SEND` (server-side
  autorisatie kan dit blokkeren).

## Statuscodes en fouten

- `HTTP 4xx/5xx` kan een versleuteld `message`-veld bevatten. De client
  ontsleutelt dit met `PRIVATE_KEY` en toont de foutmelding.
- Voorbeelden van registratiestatussen: `STATUS_OK = "2"`,
  `STATUS_NO_PIN_ON_DEVICE = "1"`, `LOCKED_IN_PORTAL = "3"`,
  `PIN_LOCKED = "4"`, `PREVENTIEFGEBLOKKEERD = "5"`, `DELETED = "9"`.
- Foutmeldingen uit de registratie-API zijn onder meer `QR_USED`,
  `QR_EXPIRED`, `QR_NOT_RECOGNIZED`, `REGISTRATION_MISSING`,
  `ACTIVATION_CODE_NOT_RECOGNIZED`, `PIN_LOCKED` en `LOCKED_IN_PORTAL`.

## Beveiligingsopmerkingen bij het protocol

- AES-CBC zonder MAC betekent dat berichten niet cryptografisch
  integriteitsbeveiligd zijn; de client vertrouwt op TLS voor transport.
- De app genereert de IV op een zwakke manier; de Python-client gebruikt een
  willekeurige IV via `os.urandom`/`secrets`.
- Bewaar `PRIVATE_KEY`, `API_KEY`, `SESSION` en je PIN nooit in git, logs of
  screenshots.
- Schrijvende endpoints/methoden kunnen echte gegevens wijzigen. Gebruik ze
  alleen bewust; de AI-integratie heeft ze standaard uitgeschakeld
  (`PDIREKT_ALLOW_WRITE=1` nodig) en de bridge vereist `--allow-write` plus
  een token.
