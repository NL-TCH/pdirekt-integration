# Security

## Geheimen en jouw account

- `creds.json` bevat de sleutels en sessie van je P-Direkt-account. Behandel
  het als een wachtwoord: niet committen, niet delen, niet in screenshots of
  issues plakken.
- De Home Assistant-integratie (`custom_components/pdirekt`) bewaart
  `api_key`, `private_key` en `session` in `.storage/core.config_entries` van
  Home Assistant. De PIN wordt niet opgeslagen. Bescherm Home
  Assistant-back-ups en de configuratiemap als wachtwoorden.
- De QR-string (`apiKey$tmpPrivateKey`) is eenmalig en tijdgebonden, maar geeft
  tijdens de geldigheid toegang tot je account. Deel hem niet.
- Te vaak een verkeerde PIN proberen kan je device/account blokkeren.
- Zet `ha_bridge.py` nooit direct op internet. Bind standaard op
  `127.0.0.1`; gebruik `--token` als je hem op je LAN aanbiedt.
- De MCP-server, Home Assistant-integratie en bridge zijn read-only. Ze kunnen
  geen wijzigingen in P-Direkt doorvoeren.

## Een probleem melden

- **Kwetsbaarheid in deze repository** (bijvoorbeeld uitlekken van
  credentials, onveilige standaardinstellingen): open een privé
  security-advisory via GitHub, of neem contact op met de maintainer. Plak
  geen echte credentials, QR-codes of persoonsgegevens in een melding.
- **Kwetsbaarheid in P-Direkt of de App-Direkt-app zelf**: meld dit via het
  responsible-disclosure-proces van P-Direkt / de Rijksoverheid. Dit project
  is onafhankelijk en niet gelieerd aan P-Direkt of het ministerie van BZK.

## Scope

Deze repository is een onofficiële client voor persoonlijk gebruik met je
eigen account. Gebruik hem niet om accounts van anderen te benaderen of de
dienst te verstoren.
