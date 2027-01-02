# P-Direkt toevoegen aan Home Assistant

Er zijn twee manieren:

1. **Direct via HACS (aanbevolen):** een echte Home Assistant-integratie
   (`custom_components/pdirekt`) die zelf met de P-Direkt API praat. Geen
   aparte brug en geen YAML nodig. Je voegt hem toe via HACS en daarna via
   **Instellingen → Apparaten & diensten → Integratie toevoegen**.
2. **Alternatief: lokale brug + YAML-sensoren.** Handig als je geen HACS
   gebruikt of alleen losse REST-sensoren wilt. Zie de sectie
   [Alternatief: brug + YAML](#alternatief-brug--yaml) onderaan.

> Deze integratie is onofficieel en niet gelieerd aan P-Direkt of het
> ministerie van BZK. De sensoren zijn **alleen-lezen**; schrijfacties kunnen
> alleen via expliciete services (zie
> [Schrijfacties](#schrijfacties-postputpatchdelete)) en gebruiken je eigen
> account.

## Belangrijk voordat je begint

- De repository staat op GitHub:
  <https://github.com/NL-TCH/pdirekt-integration>. HACS haalt de integratie
  daar vandaan. Gebruik je een eigen fork, vervang dan de URL hieronder en pas
  `codeowners`/URL's in `custom_components/pdirekt/manifest.json` aan.
- Home Assistant 2024.1 of nieuwer.
- HACS geïnstalleerd (zie [hacs.xyz](https://hacs.xyz)).
  Geen HACS? Gebruik dan de handmatige installatie hieronder.
- Een eigen P-Direkt **QR-string** (eenmalig, formaat
  `apiKey$tmpPrivateKey`) en je **5-cijferige PIN**. Of, als je al eerder
  geactiveerd hebt, de waarden uit je `creds.json`.
- Home Assistant moet verbinding kunnen maken met `api.p-direkt.nl`.

## Stap 1: repository toevoegen aan HACS

1. Open Home Assistant en ga naar **HACS**.
2. Kies links **Integraties** (Integrations).
3. Klik rechtsboven op de drie puntjes **⋮** en kies
   **Aangepaste repositories** (Custom repositories).
4. Vul bij **Repository** in:

   ```text
   https://github.com/NL-TCH/pdirekt-integration
   ```

   Kies bij **Categorie** de optie **Integratie** (Integration) en klik op
   **Toevoegen** (Add).
5. Sluit het venster. Zoek in HACS naar **P-Direkt**.
6. Klik op **Downloaden** (Download) en daarna op **Herstarten**
   (Restart) als Home Assistant daarom vraagt.

> HACS is een community-winkel en geen officiële Home Assistant-store. Daarom
> voeg je deze repository eerst als aangepaste repository toe. Daarna gedraagt
> hij zich als een normale integratie.

## Stap 2: P-Direkt toevoegen als integratie

1. Ga in Home Assistant naar **Instellingen → Apparaten & diensten**
   (Settings → Devices & services).
2. Klik op **Integratie toevoegen** (Add integration).
3. Zoek en kies **P-Direkt**.
4. Kies hoe je wilt instellen:

### Optie A: nieuwe QR-activatie (aanbevolen)

1. Kies **Nieuwe QR-activatie** en klik op **Verzenden**.
2. Plak de QR-string uit het P-Direkt-activatieproces. Dit is de volledige
   string van de vorm `apiKey$tmpPrivateKey` (twee keer 64 hex-tekens met een
   `$` ertussen). Klik op **Verzenden**.
   - De QR is eenmalig en tijdgebonden.
   - Deel de QR nooit; hij geeft toegang tot je account.
   - Bij een fout (`QR-activatie mislukt`) is de QR waarschijnlijk verlopen
     of al gebruikt. Vraag een nieuwe QR aan via het officiële P-Direkt-proces.
3. Vul je **5-cijferige PIN** twee keer in en klik op **Verzenden**.
   - De integratie activeert het device, zet de PIN en logt in.
   - De PIN wordt opgeslagen in de Home Assistant-configuratie
     (`.storage/core.config_entries`), zodat de integratie automatisch opnieuw
     kan inloggen als je sessie verloopt. Bescherm je back-ups en
     configuratiemap als wachtwoorden.
   - Probeer niet herhaaldelijk een verkeerde PIN; dat kan je device/account
     blokkeren.
   - **Laat het venster open** tot de melding verschijnt dat P-Direkt is
     toegevoegd. Als je na de QR-stap afbreekt, kan de QR al verbruikt zijn.
4. Klaar! Je krijgt een apparaat **P-Direkt** met deze entiteiten:

   - **Verlof resterend (uren)**
   - **Verlof resterend (weken)**
   - **Dagen tot salaris**
   - **Dagen tot volgend verlof**
   - **Bevallingsverlof**
   - **Vakantie-uren** — code `0110`
   - **IKB-Gekregen uren** — code `0700`
   - **IKB-Spaarverlof** — code `0710`
   - **IKB totaal (uren)** — som van IKB-Gekregen en IKB-Spaarverlof
   - **IKB-budget** — actueel IKB-budget met uitgaven in de attributen
   - **Bijzondere verlofsoorten** — beschikbare bijzondere verlofsoorten met uitleg
   - **Verlofsoorten met saldo** — attribuut `soorten` bevat codes, namen en saldi
   - **Verlofbalans (regels)** — attribuut `regels` bevat recht, restant en overdracht
   - **Verlofregistraties** — attribuut `komend` en `registraties` met id, datums, uren en status
   - **Volgend verlof startdatum**
   - **Salarisdocumenten** — attribuut `documenten` met namen en typen
   - **Onderhoud actief** (binaire sensor)

   De exacte entity-ID's hangen af van je Home Assistant-taal en naamgeving,
   bijvoorbeeld `sensor.p_direkt_verlof_resterend_uren`.

### Optie B: bestaande creds.json (geavanceerd)

Gebruik deze optie als je al via de CLI hebt geactiveerd en een `creds.json`
hebt, of als je geen nieuwe QR wilt gebruiken.

1. Open je `creds.json` lokaal (deel de inhoud niet).
2. Kies **Bestaande creds.json (geavanceerd)**.
3. Vul in:
   - **API_KEY (apiKey)**: de waarde `apiKey` uit `creds.json` (64 hex-tekens).
   - **PRIVATE_KEY (privateKey)**: de waarde `privateKey` (64 hex-tekens).
   - **SESSION (optioneel)**: de waarde `session`, als die erin staat.
   - **PIN (optioneel)**: je 5-cijferige PIN. Verplicht als er geen geldige
     sessie is; anders probeert de integratie alleen in te loggen als de
     sessie verlopen is. Als je de PIN hier invult, wordt hij opgeslagen voor
     automatisch opnieuw inloggen.
4. Klik op **Verzenden**. De integratie controleert de gegevens en logt in.

> De integratie bewaart `api_key`, `private_key`, `session` en (als je de PIN
> invult of later via reauth opgeeft) je PIN in de configuratie van Home
> Assistant (in `.storage/core.config_entries`). Bescherm je Home
> Assistant-back-ups en configuratiemap alsof het wachtwoorden zijn.

## Stap 3: sensoren op je dashboard zetten (optioneel)

1. Open je dashboard en kies **Bewerken** (potloodje).
2. Kies **Kaart toevoegen → Entiteiten**.
3. Selecteer de P-Direkt-entiteiten die je wilt tonen en klik op **Toevoegen**.
4. Sla het dashboard op.

De integratie werkt ook zonder dashboard: sensoren zijn beschikbaar voor
automatiseringen, templates en de geschiedenis.

## Sessie verlopen: opnieuw inloggen

Een sessie is niet eeuwig geldig. De integratie bewaart je 5-cijferige PIN in
de Home Assistant-configuratie en logt automatisch opnieuw in wanneer de
sessie verloopt; normaal hoef je de PIN dus niet elke dag opnieuw in te vullen.

Als automatisch inloggen mislukt (bijvoorbeeld door een gewijzigde PIN of een
tijdelijke blokkade), verwijdert de integratie de opgeslagen PIN om herhaalde
pogingen te voorkomen en verschijnt in Home Assistant een melding om opnieuw
te authenticeren. Klik daarop en vul je PIN in. De integratie maakt een nieuwe
sessie aan, slaat de PIN op en herlaadt zichzelf.

- De PIN staat in `.storage/core.config_entries`; bescherm je Home
  Assistant-back-ups en configuratiemap als wachtwoorden.
- Let op: als P-Direkt maar één actieve sessie per account toestaat, kan een
  nieuwe login vanuit de app of Home Assistant de andere sessie laten verlopen;
  Home Assistant logt dan automatisch opnieuw in met de opgeslagen PIN.

- Probeer niet herhaaldelijk een verkeerde PIN; dat kan blokkeren.
- Werkt opnieuw inloggen niet omdat je PIN geblokkeerd is, gebruik dan het
  officiële P-Direkt-kanaal om de blokkade op te heffen.
- Je kunt ook de integratie verwijderen en opnieuw toevoegen via
  **Bestaande creds.json** als je de sleutels nog hebt.

## Handmatige installatie zonder HACS

1. Kopieer de map `custom_components/pdirekt` naar de configuratiemap van
   Home Assistant, zodat je dit krijgt:

   ```text
   /config/custom_components/pdirekt/manifest.json
   /config/custom_components/pdirekt/__init__.py
   /config/custom_components/pdirekt/config_flow.py
   /config/custom_components/pdirekt/coordinator.py
   /config/custom_components/pdirekt/sensor.py
   /config/custom_components/pdirekt/binary_sensor.py
   /config/custom_components/pdirekt/services.py
   /config/custom_components/pdirekt/services.yaml
   /config/custom_components/pdirekt/const.py
   /config/custom_components/pdirekt/pdirekt_api.py
   /config/custom_components/pdirekt/translations/nl.json
   /config/custom_components/pdirekt/translations/en.json
   ```

   Op Home Assistant OS staat de configuratiemap onder `/config` (bijvoorbeeld
   via de Samba- of SSH-add-on of de File editor).
2. Herstart Home Assistant.
3. Ga verder met **Stap 2: P-Direkt toevoegen als integratie** hierboven.
4. Bijwerken doe je handmatig door de map opnieuw te kopiëren en te
   herstarten.

## Wat doet de integratie precies?

- Bij instellen via QR: `POST /api_reg/v1/registration` (QR-activatie),
  `POST /api_reg/v1/status` (PIN zetten) en `POST /api_reg/v1/session`
  (inloggen). Daarna worden de sessiesleutels en je PIN bewaard in
  `.storage/core.config_entries`, zodat automatisch opnieuw inloggen mogelijk
  is.
- Periodiek (elke 15 minuten) worden voor de sensoren alleen deze read-only
  endpoints opgevraagd:
  - `/api/v1/leaveBalanceTotal`
  - `/api/v1/nextPay`
  - `/api/v1/nextLeave`
  - `/api/v1/bevallingsverlof`
  - `/api_maint/v1/status/status`
- Schrijfacties gebeuren **alleen** wanneer jij of een automatisering
  expliciet een van de services hieronder aanroept. De integratie doet zelf
  geen wijzigingen.
- Bij een API-fout of onderhoud leest de integratie
  `/api_maint/v1/status/status` uit en plaatst de officiële melding als
  **persistente melding** in Home Assistant (en in het logboek). Zodra de
  API weer werkt, verdwijnt die melding vanzelf.
- Alle verzoeken lopen rechtstreeks van Home Assistant naar
  `api.p-direkt.nl` met TLS-verificatie. Er is geen tussenliggende brug of
  externe server nodig.

## Schrijfacties (POST/PUT/PATCH/DELETE)

De integratie heeft services voor verlof, formulieren en het wijzigen van
personeelsgegevens. Je vindt ze in Home Assistant onder
**Ontwikkelaarshulpmiddelen → Acties** (Developer tools → Actions) en je kunt
ze gebruiken in scripts en automatiseringen.

> **Let op:** deze services wijzigen echte P-Direkt-gegevens. Test eerst met
> read-only events (`INIT`, `CHECK`) en controleer het resultaat in de
> officiële P-Direkt-app of het portal. Gebruik alleen je eigen account.
>
> Services zijn **acties**, geen entiteiten. Je vindt ze onder
> **Ontwikkelaarshulpmiddelen → Acties** (Developer tools → Actions); zoek
> bijvoorbeeld op `pdirekt.update_iban`. Ze verschijnen niet in de lijst met
> entiteiten. Voor een knop op je dashboard maak je een script of automatisering
> die de actie aanroept.

### `pdirekt.call_api`

Willekeurige geauthenticeerde API-call. Velden:

- `method` (verplicht): `GET`, `POST`, `PUT`, `PATCH` of `DELETE`
- `base` (optioneel, standaard `/api/v1`): `/api/v1`, `/salary/v1`,
  `/api_maint/v1`, `/api_reg/v1` of `/upload/v1`
- `path` (verplicht): pad beginnend met `/`, bijvoorbeeld `/form`
- `data` (optioneel): JSON-object voor de requestbody; wordt met je sleutel
  versleuteld
- `entry_id` (optioneel): alleen nodig als je meerdere P-Direkt-configuraties
  hebt

Voorbeeld als YAML-actie:

```yaml
action: pdirekt.call_api
data:
  method: PUT
  base: /api/v1
  path: /employeeNameSubmit
  data:
    voornaam: "..."
```

### `pdirekt.submit_form`

Verstuurt `POST /api/v1/form` met een scenario en event. Velden:

- `scenario` (verplicht): bijvoorbeeld `IKB`, `YWGV`, `TRAJECT`, `YOV4`,
  `YZVF`, `YHYB`, `YRBV`, `YZSV`, `YAGV` of `YGUK`
- `event` (verplicht): bijvoorbeeld `CHECK`, `SAVE` of `SEND`
- `special_data` (optioneel): JSON-object met formuliervelden (`specialData`)
- `entry_id` (optioneel): alleen nodig bij meerdere configuraties

Voorbeeld:

```yaml
action: pdirekt.submit_form
data:
  scenario: TRAJECT
  event: SEND
  special_data:
    postcode: "1234AB"
```

### `pdirekt.register_leave`

Verlof registreren via `POST /api/v1/leave`. Velden:

- `start_date` (verplicht): eerste dag, `JJJJ-MM-DD`
- `end_date` (verplicht): laatste dag, `JJJJ-MM-DD`
- `absence_type` (verplicht): code uit de attributen van **Verlofsoorten met
  saldo**, bijvoorbeeld `0110` voor Vakantie-uren
- `hours` (verplicht): aantal verlofuren
- `check_only` (optioneel, standaard `false`): `true` controleert alleen en
  slaat niets op; `false` registreert echt
- `entry_id` (optioneel)

```yaml
action: pdirekt.register_leave
data:
  start_date: "2027-01-04"
  end_date: "2027-01-04"
  absence_type: "0110"
  hours: 8
  check_only: true
```

Het antwoord bevat bij `check_only: true` onder meer `balance` met
`remainingBefore`, `remainingAfter` en `deducted`.

### `pdirekt.change_leave`

Bestaande verlofregistratie wijzigen via `POST /api/v1/leaveChange`. Velden:
`old_start_date`, `old_end_date`, `old_absence_type`, `old_hours`,
`new_start_date`, `new_end_date`, `new_absence_type`, `new_hours`, optioneel
`check_only` en `entry_id`.

```yaml
action: pdirekt.change_leave
data:
  old_start_date: "2026-01-12"
  old_end_date: "2026-01-12"
  old_absence_type: "0110"
  old_hours: 4
  new_start_date: "2026-01-13"
  new_end_date: "2026-01-13"
  new_absence_type: "0110"
  new_hours: 4
  check_only: true
```

### `pdirekt.delete_leave`

Verlofregistratie verwijderen via
`POST /api/v1/leaveDelete/{request_id}/{status}`. Velden: `request_id`
(verplicht, te vinden in de attributen van **Verlofregistraties**), `status`
(optioneel, standaard `POSTED`) en `entry_id`.

### Personeelsgegevens wijzigen

Deze services roepen dezelfde endpoints aan als de app. Ze wijzigen echte
gegevens; controleer de waarden in de officiële app/het portaal.

- `pdirekt.update_marital_status` — `code` (0 ongehuwd, 1 gehuwd, 2
  geregistreerd partnerschap, 3 samenlevend met contract, 4 samenlevend zonder
  contract, 5 duurzaam gescheiden, 6 weduwe/weduwnaar, 9 n.v.t.) en `date`.
- `pdirekt.update_name` — optioneel `nickname`, `prefix2`, `partnername`,
  `title`, `title2`, `nameformat`; niet-opgegeven velden blijven behouden.
- `pdirekt.update_iban` — `iban`, `start_date`; `pdirekt.delete_iban` —
  `start_date`.
- `pdirekt.update_private_phone` / `pdirekt.update_business_phone` — `phone`.
- `pdirekt.update_home_address` — `start_date`, `postcode`, `house_number`,
  optioneel `addition`, `street`, `residence`; `pdirekt.delete_home_address`
  — `start_date`.
- `pdirekt.add_emergency_contact` — `contact`, `phone`, `postcode`,
  `house_number`, optioneel `addition`, `street`, `residence`, optioneel
  `start_date` en `end_date`; `pdirekt.delete_emergency_contact` — `seqnr`,
  `start_date`, `end_date`.
- `pdirekt.add_postal_address` — `start_date`, `postcode`, `house_number`,
  optioneel `addition`, `street`, `residence`; `pdirekt.delete_postal_address`
  — `start_date`, `end_date`.

Voorbeeld:

```yaml
action: pdirekt.update_private_phone
data:
  phone: "0612345678"
```

> Verwijderen (`delete_*`) en wijzigen van IBAN, adres of burgerlijke staat
> zijn echte wijzigingen. Gebruik ze alleen bewust en test eerst met
> `pdirekt.call_api` met een `GET` als je wilt controleren wat er nu staat.

### IKB, YWGV, TRAJECT en bijzonder verlof

Deze relatief complexe formulieren lopen via `POST /api/v1/form`. Naast de
generieke service `pdirekt.submit_form` zijn er gerichte acties:

- `pdirekt.submit_werkgeversverklaring` — `comments` (optioneel),
  `additional_needed` (optioneel). Verstuurt YWGV `CREATE`/`SEND`.
- `pdirekt.submit_ikb` — `event` (`CHECK` of `SEND`) en optioneel
  `special_data` (JSON-object). Voorbeeld voor IKB-uitbetalen gebruikt
  `special_data` met velden zoals `actie`, `maand`, `product`, `bedrag`;
  controleer eerst met `CHECK`.
- `pdirekt.save_traject` — `special_data` met trajectgegevens (o.a. `soort`,
  `naam`, `soortReis`, `soortVergoeding`, `routes`,
  `redenenHogeVergoeding`, `redenHogeVergoedingTekst`). Verstuurt TRAJECT
  `SAVE`.
- `pdirekt.submit_special_leave` — `scenario` (`YOV4`, `YZVF`, `YAGV`,
  `YRBV`, `YZSV`, `YBGV` of `YASO`), `event` (bijv. `CHECK`, `CALCULATE`,
  `SEND`) en optioneel `special_data`.

> **Beperking:** IKB-producten waarbij bestanden moeten worden geüpload
> (bijlagen) worden nog niet ondersteund; de upload-API is niet in deze
> integratie opgenomen. Voor complexe of nog niet vooraf ingevulde
> formuliervelden kun je `pdirekt.submit_form` gebruiken met een eigen
> `special_data`-object.

Alle services hebben `supports_response` aan staan. In een script kunt je het
antwoord opvragen met `response_variable`:

```yaml
- action: pdirekt.submit_form
  data:
    scenario: YWGV
    event: SAVE
    special_data:
      "...": "..."
  response_variable: pdirekt_antwoord
```

Na een schrijfactie ververst de integratie automatisch de sensoren.

## Problemen oplossen

**HACS ziet de repository niet / geen integratie gevonden**
- Staat de repository openbaar op GitHub? HACS kan geen privérepo's lezen
  zonder extra configuratie.
- Staat de default branch op `main` en bevat die `hacs.json` en
  `custom_components/pdirekt/manifest.json`?
- Heb je bij **Aangepaste repositories** de categorie **Integratie** gekozen?
- Kijk in de HACS-logboeken (Instellingen → Systeem → Logboeken) voor de
  exacte foutmelding.

**`Kan geen verbinding maken met P-Direkt`**
- Controleer of Home Assistant internettoegang heeft en of
  `https://api.p-direkt.nl` bereikbaar is.
- Probeer het later opnieuw; P-Direkt kan onderhoud hebben (de binaire sensor
  **Onderhoud actief** laat dat zien).

**`QR-activatie mislukt`**
- De QR is eenmalig en tijdgebonden. Vraag een nieuwe QR aan via het
  officiële P-Direkt-proces.
- Heb je de string volledig gekopieerd, inclusief de `$` en zonder spaties of
  regeleinden? Het formaat is `64hex$64hex`.
- Was dit device al geactiveerd en heb je `creds.json`? Gebruik dan
  **Bestaande creds.json**.

**`PIN instellen of inloggen mislukt`**
- Controleer je PIN (5 cijfers) en of beide invoervelden gelijk zijn.
- Probeer niet herhaaldelijk opnieuw; na te veel fouten kan P-Direkt
  blokkeren.
- Controleer of je de juiste PIN gebruikt die bij deze activatie hoort.

**Entiteiten blijven `onbeschikbaar` / `unknown`**
- Klik op de integratie en kijk of er een melding staat om opnieuw in te
  loggen.
- Controleer **Instellingen → Systeem → Logboeken** en filter op `pdirekt`.
- Herlaad de integratie via de drie puntjes bij de integratie:
  **Herladen** (Reload).

**Ik heb de integratie per ongeluk verwijderd**
- Een nieuwe QR is eenmalig; als je nog `creds.json` hebt, gebruik
  **Bestaande creds.json**. Anders vraag je een nieuwe QR aan.

## Alternatief: brug + YAML

Wil je geen custom integration gebruiken, dan kun je de lokale Python-brug
draaien en losse REST-sensoren in YAML zetten. Dat vereist wel een apart
Python-proces naast Home Assistant en bewerken van `configuration.yaml`.

Zie daarvoor de sectie **Home Assistant** in de [hoofd-README](../README.md#home-assistant)
en de bestanden:

- [`ha_bridge.py`](../ha_bridge.py)
- [`examples/homeassistant/configuration.yaml`](../examples/homeassistant/configuration.yaml)
- [`examples/systemd/pdirekt-bridge.service`](../examples/systemd/pdirekt-bridge.service)

De brug is standaard alleen-lezen en luistert alleen op `127.0.0.1`. Met
`--allow-write --token '...'` kun je ook schrijfacties via de brug doen; zie de
hoofd-README. Zet de brug nooit rechtstreeks op internet.
