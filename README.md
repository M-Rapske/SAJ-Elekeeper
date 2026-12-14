<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/dark_logo.png">
    <img src="images/logo.png" alt="SAJ Elekeeper" width="370">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Default-41BDF5.svg" alt="HACS"></a>
  <a href="https://github.com/M-Rapske/SAJ-Elekeeper/releases"><img src="https://img.shields.io/github/v/release/M-Rapske/SAJ-Elekeeper" alt="Release"></a>
  <a href="https://github.com/M-Rapske/SAJ-Elekeeper/actions/workflows/validate.yml"><img src="https://github.com/M-Rapske/SAJ-Elekeeper/actions/workflows/validate.yml/badge.svg" alt="Validate"></a>
  <a href="LICENSE.md"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="MIT"></a>
</p>

# SAJ Elekeeper for Home Assistant

**English** · [Deutsch](#deutsch)

Home Assistant custom integration for the private SAJ Elekeeper web API. It monitors the plant and every component reported by the API **except Smart Plugs**.

The separate integration [SAJ Elekeeper Smart Plug](https://github.com/M-Rapske/SAJ-Elekeeper-Smart-Plug) handles Smart Plugs. Both integrations can be used side by side.

## Supported data

- PV, load, grid and battery power – each as its own Home Assistant device for a clear structure
- Daily and lifetime energy for PV, consumption, grid import/export and battery (usable in the Energy dashboard)
- Battery state of charge and power direction
- Battery health, voltage, current and temperature as well as self-consumption power, if the Elekeeper API provides them for the plant. These sensors are created as soon as a value arrives.
- Operating mode and power flow directions
- Every device from the API that is not a Smart Plug, such as inverter, eManager, battery and wallbox; the wallbox gets its own device
- Known device values as typed sensors; additional API fields without a clear meaning are created as disabled expert sensors that can be enabled individually

Smart Plug devices and their values are filtered out on purpose and do not create entities.

## Installation

### HACS

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=M-Rapske&repository=SAJ-Elekeeper&category=integration)

1. Search for **SAJ Elekeeper** in HACS (or use the button above).
2. Download it and restart Home Assistant.

### Manual

Copy the folder [`custom_components/saj_elekeeper`](custom_components/saj_elekeeper) to `/config/custom_components/saj_elekeeper` and restart Home Assistant.

## Setup

[![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=saj_elekeeper)

1. Open **Settings → Devices & services → Add integration**.
2. Select **SAJ Elekeeper**.
3. Enter the region, **username or email address** and password.
4. If the account has several plants, select the plant.

The update interval can be changed afterwards under **Configure**, in whole minutes from 1 to 1,440. The default is five minutes so the private cloud API is not polled more often than necessary. If connection or response errors repeat, do not use an interval below five minutes.

To change username or password later, open the integration, choose **⋮ → Reconfigure** and enter the new credentials. The plant and its entities are kept.

## Notes

- The Elekeeper API is private and can change at any time.
- On API error `10002: Please login first` the integration logs in again automatically and retries the request once.
- Only a rejected login asks for the password again. Temporary server errors during login are retried at the next interval. Every failed login is logged as a warning with the error code.
- The integration uses the current V2 endpoints of the Elekeeper web portal for login, power flow and energy overview and talks to the selected regional server directly.
- If the direct Elekeeper gateway returns HTTP 404 during a server migration, the integration switches to the parallel V2 gateway path and keeps it for the session.
- Elekeeper currently accepts the private web API only with the portal's browser user agent. The integration sets it itself; no browser extension or Home Assistant change is required.
- If the statistics or live power flow endpoint answers empty or with HTML for a while, the request is retried at the next interval. Sensors depending on these endpoints show `unknown` meanwhile.
- Wallboxes are also detected through Elekeeper's V2 smart device list; Smart Plugs are still dropped from it.
- Historical chart endpoints are not polled every minute; Home Assistant records long-term data from the live sensors instead.
- Not every SAJ device reports every value. Empty entities are normal for unsupported components.
- Brand images are in `custom_components/saj_elekeeper/brand/` and are shown from Home Assistant 2026.3.
- Unofficial project, not affiliated with or supported by SAJ.

## Support

Please use the [issue form](https://github.com/M-Rapske/SAJ-Elekeeper/issues/new/choose) and add the Home Assistant log lines containing `saj_elekeeper` and the integration's diagnostics file. The diagnostics contain a shortened device discovery (model, type, serial number suffix and field names), but no credentials, tokens or measurements; plant ID and plant name are redacted.

## License

MIT – see [LICENSE.md](LICENSE.md).

---

<a id="deutsch"></a>

# SAJ Elekeeper für Home Assistant (Deutsch)

[English](#saj-elekeeper-for-home-assistant) · **Deutsch**

Home-Assistant-Custom-Integration für die private SAJ-Elekeeper-Web-API. Diese Integration überwacht die Anlage und alle von der API gemeldeten **Komponenten außer Smart Plugs**.

Die separate Integration [SAJ Elekeeper Smart Plug](https://github.com/M-Rapske/SAJ-Elekeeper-Smart-Plug) bleibt für Steckdosen zuständig. Beide Integrationen können parallel verwendet werden.

## Unterstützte Daten

- PV-, Last-, Netz- und Batterieleistung – jeweils als getrennte Home-Assistant-Geräte für eine klare Zuordnung
- Tages- und Gesamtenergien für PV, Verbrauch, Netzbezug/-einspeisung sowie Batterie (im Energie-Dashboard nutzbar)
- Batterieladezustand und Betriebsrichtung
- Gesundheitszustand, Spannung, Strom und Temperatur der Batterie sowie Eigenverbrauchsleistung, sofern die Elekeeper-API sie für die Anlage liefert. Diese Sensoren werden angelegt, sobald ein Wert vorliegt.
- Betriebsmodus und Leistungsflussrichtungen
- Alle nicht als Smart Plug erkannten Geräte aus der API, etwa Wechselrichter, eManager, Batterie und Wallbox; die Wallbox wird als eigenes Gerät angelegt
- Bekannte Gerätewerte als typisierte Sensoren; zusätzliche, nicht eindeutig benennbare API-Felder werden als deaktivierte Experten-Sensoren angelegt und können bei Bedarf einzeln aktiviert werden

Smart-Plug-Geräte und deren Werte werden ausdrücklich gefiltert und nicht als Entitäten angelegt.

## Installation

### HACS

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=M-Rapske&repository=SAJ-Elekeeper&category=integration)

1. In HACS nach **„SAJ Elekeeper“** suchen (oder den Button oben verwenden).
2. Herunterladen und Home Assistant neu starten.

### Manuell

Den Ordner [`custom_components/saj_elekeeper`](custom_components/saj_elekeeper) nach `/config/custom_components/saj_elekeeper` kopieren und Home Assistant neu starten.

## Einrichtung

[![Integration hinzufügen](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=saj_elekeeper)

1. **Einstellungen → Geräte & Dienste → Integration hinzufügen** öffnen.
2. **SAJ Elekeeper** auswählen.
3. Region, **Benutzername oder E-Mail-Adresse** und Passwort eingeben.
4. Bei mehreren Anlagen die gewünschte Anlage auswählen.

Das Aktualisierungsintervall lässt sich anschließend unter **Konfigurieren** in ganzen Minuten von 1 bis 1.440 einstellen. Der Standard beträgt fünf Minuten, damit die private Cloud-API nicht unnötig häufig abgefragt wird. Bei wiederholten Verbindungs- oder Antwortfehlern sollte kein Intervall unter fünf Minuten verwendet werden.

Benutzername oder Passwort lassen sich später über die Integration unter **⋮ → Neu konfigurieren** ändern. Anlage und Entitäten bleiben dabei erhalten.

## Hinweise

- Die Elekeeper-API ist privat und kann sich jederzeit ändern.
- Die Integration meldet sich bei dem API-Fehler `10002: Please login first` automatisch erneut an und wiederholt den Abruf einmal.
- Nur eine abgelehnte Anmeldung führt zur erneuten Passwortabfrage. Vorübergehende Serverfehler bei der Anmeldung werden beim nächsten Intervall wiederholt. Jede fehlgeschlagene Anmeldung wird mit Fehlercode als Warnung protokolliert.
- Die Integration verwendet die aktuellen V2-Endpunkte des Elekeeper-Webportals sowohl für die Anmeldung als auch für Leistungsfluss und Energieübersicht. Der eingestellte Regionalserver wird dabei direkt angesprochen.
- Liefert das direkte Elekeeper-Gateway während einer Serverumstellung HTTP 404, wechselt die Integration automatisch auf den parallel angebotenen V2-Gateway-Pfad und verwendet ihn für die weitere Sitzung.
- Elekeeper akzeptiert die private Web-API derzeit nur mit der Browserkennung des Portals. Die Integration setzt diese Kennung selbst; eine Browser-Erweiterung oder Änderung an Home Assistant ist nicht erforderlich.
- Antwortet Elekeepers Statistik- oder Live-Leistungsfluss-Endpunkt vorübergehend leer oder mit HTML, wird der Abruf beim nächsten Intervall wiederholt. Die von diesen Endpunkten abhängigen Sensoren zeigen in diesem Zeitraum `unbekannt` an.
- Wallboxen werden zusätzlich über Elekeepers V2-Smart-Geräteliste erkannt; Smart Plugs werden daraus weiterhin verworfen.
- Historische Diagramm-Endpunkte werden nicht im Minutentakt abgefragt; die Langzeitdaten werden stattdessen von Home Assistant aus den Live-Sensoren aufgezeichnet.
- Nicht jedes SAJ-Gerät liefert jeden Wert. Leere Entitäten sind daher bei nicht unterstützten Komponenten normal.
- Eigene Logos liegen in `custom_components/saj_elekeeper/brand/` und werden ab Home Assistant 2026.3 angezeigt.
- Inoffizielles Projekt, nicht mit SAJ verbunden oder von SAJ unterstützt.

## Unterstützung

Bei Problemen bitte das [Fehlerformular](https://github.com/M-Rapske/SAJ-Elekeeper/issues/new/choose) verwenden und die Home-Assistant-Logs mit `saj_elekeeper` sowie eine Diagnose-Datei der Integration beifügen. Die Diagnose enthält eine gekürzte Geräteerkennung (Modell, Typ, Seriennummer-Endung und Feldnamen), aber keine Zugangsdaten, Tokens oder Messwerte; Anlagen-ID und Anlagenname werden entfernt.

## Lizenz

MIT – siehe [LICENSE.md](LICENSE.md).
