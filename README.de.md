# Wattfish

[English](README.md) · **Deutsch**

Wattfish ist eine inoffizielle [Sailfish-OS](https://sailfishos.org)-App, mit
der du vernetzte Autos vom Telefon aus fernsteuern kannst. Als erstes Backend
wird die **SAIC-iSmart**-Cloud unterstützt, die von **MG** (z. B. MG4 Electric)
und Maxus genutzt wird.

Die Oberfläche ist in QML mit Sailfish Silica geschrieben, die Logik in
Python; verbunden sind beide über
[PyOtherSide](https://github.com/thp/pyotherside). Die SAIC-API wird über
[saic-python-client-ng](https://github.com/SAIC-iSmart-API/saic-python-client-ng)
angesprochen – gekapselt hinter einer markenneutralen Provider-Schnittstelle,
damit später weitere Marken oder APIs ergänzt werden können.

**Website:** [hkirn.github.io](https://hkirn.github.io) ·
**Downloads:** [Releases](https://github.com/hkirn/Wattfish-MG/releases) ·
**[Kurzanleitung](docs/Kurzanleitung.md)**

> **Hinweis:** Wattfish steht in keiner Verbindung zu SAIC Motor, MG oder Jolla
> und wird von ihnen weder unterstützt noch empfohlen. Die App nutzt eine
> inoffizielle API, die sich jederzeit ändern kann. Nutzung auf eigene Gefahr –
> besonders bei Befehlen, die das Fahrzeug öffnen.

---

## Screenshots

| Fahrzeug | Reifendruck | Klima & Heizung | Position | Einstellungen | Cover |
|:---:|:---:|:---:|:---:|:---:|:---:|
| <img src="docs/screenshots/vehicle.png" width="200" alt="Fahrzeugseite: Ladestand, Reichweite, Zugang und Kacheln mit weiteren Werten"> | <img src="docs/screenshots/tyres.png" width="200" alt="Fahrzeugseite nach unten gescrollt: Auto von oben mit dem Druck jedes Reifens"> | <img src="docs/screenshots/climate.png" width="200" alt="Klima und Heizung: Temperatur, Gebläse, Starten, Enteisen und Heizungen"> | <img src="docs/screenshots/position.png" width="200" alt="Position: Karte mit dem Auto, Zeitpunkt und GPS-Empfang (Koordinaten überdeckt)"> | <img src="docs/screenshots/settings.png" width="200" alt="Einstellungen: Fahrzeug, Sicherheitscode, Karte und Datenschutz"> | <img src="docs/screenshots/cover.png" width="200" alt="App-Cover auf dem Startbildschirm mit Ladestand, Akkubalken und Reichweite"> |

*Aufgenommen auf einem Sailfish-OS-Telefon mit einem echten MG4 Electric
(deutsche Oberfläche; die FIN ist verpixelt).*

---

## Inhalt

- [Funktionen](#funktionen)
- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
- [Erste Schritte](#erste-schritte)
- [Bedienung](#bedienung)
- [Sicherheitscode](#sicherheitscode)
- [Kommandozeile (`wattfish-cli`)](#kommandozeile-wattfish-cli)
- [Daten und Datenschutz](#daten-und-datenschutz) · [API-Protokoll](#api-protokoll)
- [Architektur](#architektur)
- [Weitere Marke oder API hinzufügen](#weitere-marke-oder-api-hinzufügen)
- [Aus dem Quellcode bauen](#aus-dem-quellcode-bauen)
- [Testen](#testen)
- [Übersetzungen und Icon](#übersetzungen-und-icon)
- [Drittanbieter-Library und Python 3.11](#drittanbieter-library-und-python-311)
- [Ausblick](#ausblick)
- [Lizenzen](#lizenzen)
- [Autor](#autor)

---

## Funktionen

| Bereich | Was du tun kannst |
|---|---|
| **Status** | Ladestand, elektrische Reichweite, Ladeleistung und Restzeit, Zentralverriegelung, Türen, Fenster, Heckklappe, Motorhaube, Innen- und Außentemperatur, Kilometerstand, 12-V-Batterie, Reifendruck, Lade- und Steckerzustand |
| **Zugang** | Verriegeln, entriegeln, Heckklappe öffnen – Entriegeln und Heckklappe optional mit [Sicherheitscode](#sicherheitscode) geschützt |
| **Klima** | Klimaanlage mit Zieltemperatur und Gebläsestufe starten/stoppen, Frontscheibe enteisen |
| **Heizung** | Sitzheizung vorne (Stufen), Sitzheizung hinten (an/aus, falls vorhanden), Lenkrad- und Heckscheibenheizung |
| **Laden** | Laden starten und stoppen (an einem MG4 bestätigt), im Auto eingestellten AC-Ladestrom anzeigen |
| **Position** | Letzte bekannte GPS-Position mit Alter und Empfang, Karte von OpenStreetMap (abschaltbar), in Karten-App öffnen, Koordinaten kopieren |
| **Cover** | Ladestand, Reichweite, Ladeleistung und Schlosszustand auf dem Sailfish-Cover, mit Aktualisieren-Aktion |
| **Sonstiges** | Deutsche und englische Oberfläche, Hoch- und Querformat, Demo-Fahrzeug zum Testen ohne Auto, Kommandozeilenwerkzeug |

Funktionen, die das Fahrzeug nicht unterstützt, blendet die App automatisch aus.

Befehle laufen über die Cloud des Herstellers und wecken das Auto auf; das
kann bis zu etwa 30 Sekunden dauern. Die App zeigt zuerst die letzten auf dem
Server gespeicherten Werte (schnell, weckt das Auto nicht); zum Abrufen der
aktuellen Werte nach unten ziehen und *Aktualisieren* wählen. Holst du die App wieder in den Vordergrund, übernimmt
sie neuere Werte vom Server (höchstens einmal pro Minute, weckt das Auto
ebenfalls nicht); veraltete Werte, die der Server nicht speichert, etwa
Ladeleistung und Innentemperatur, verschwinden dann bis zum nächsten
*Aktualisieren*. Nach einem Befehl
zeigt die App den neuen Zustand sofort an, wenn die Antwort des Autos ihn
enthält; sonst fragt sie den aktuellen Status ab – auch wenn der Befehl einen
Fehler gemeldet hat, denn das Auto kann ihn trotzdem ausgeführt haben (der
Server antwortet manchmal mit Fehler 500, obwohl das Auto geschaltet hat). Zeigt
der Status danach den gewünschten Zustand, gilt der Befehl als erfolgreich und
es erscheint keine Fehlermeldung. Dafür zählen nur aktuelle Daten vom Auto: Die
auf dem Server gespeicherten Werte können älter sein als der Befehl.

Am echten MG4 Electric bestätigt: Status, Klima (Zieltemperatur), Sitzheizung
und Ladeleistung.

## Voraussetzungen

**Auf dem Telefon**

- Sailfish OS 5.x (gebaut mit dem SDK für 5.1, getestet auf einem Jolla
  Phone mit 5.2, aarch64)
- Ein Konto in der Hersteller-App (MG iSMART), mit dem das Auto **verknüpft**
  ist (siehe [Zuerst das Auto verknüpfen](#zuerst-das-auto-verknüpfen))
- Entwicklermodus zum Installieren des RPM (Einstellungen → Entwicklerwerkzeuge)

Die Laufzeitabhängigkeiten (`pyotherside-qml-plugin-python3-qt5`, Python 3,
Silica, QtLocation mit dem OpenStreetMap-Plugin, Sailfish Secrets) kommen aus den
Jolla-Repositories und werden von `pkcon` automatisch mitinstalliert.

**Zum Bauen**

- [Sailfish SDK](https://docs.sailfishos.org/Tools/Sailfish_SDK/) mit dem
  Kommandozeilenwerkzeug `sfdk` und den Build-Targets für SailfishOS 5.1
- `git`, `python3` (≥ 3.10) mit `pip`; für die Tests auf dem PC zusätzlich
  `pytest` und `pycryptodome`; zum Neuzeichnen des Icons `Pillow`

## Installation

### Mit `deploy.sh` (empfohlen)

Im Entwicklermodus des Telefons *Remote-Verbindung* einschalten und ein
Passwort setzen. Dort steht auch die IP-Adresse des Telefons (per USB
`192.168.2.15`).

```bash
./deploy.sh                          # neuestes RPM aus build-aarch64/RPMS/
./deploy.sh pfad/zu/wattfish.rpm     # ein bestimmtes RPM
```

Das Skript fragt nach der IP-Adresse und

1. kopiert das RPM per `scp` auf das Telefon,
2. installiert es mit `devel-su pkcon install-local`,
3. löscht das RPM danach wieder vom Telefon – auch wenn die Installation
   fehlgeschlagen ist.

Das Entwicklermodus-Passwort gibst du zweimal ein: einmal für SSH (alle
Schritte nutzen eine gemeinsame Verbindung) und einmal für `devel-su`.

### Manuell

```bash
scp build-aarch64/RPMS/wattfish-<version>-1.aarch64.rpm defaultuser@192.168.2.15:
ssh defaultuser@192.168.2.15
devel-su pkcon -y install-local wattfish-<version>-1.aarch64.rpm
rm wattfish-<version>-1.aarch64.rpm
```

Für ein Update die Version in `rpm/wattfish.spec` erhöhen, neu bauen und das
neue RPM genauso installieren. Installation prüfen oder entfernen (auf dem
Telefon):

```bash
rpm -q wattfish
devel-su pkcon remove wattfish
```

## Erste Schritte

### Zuerst das Auto verknüpfen

Das Auto muss mit der **Hersteller-App** (MG iSMART) mit deinem Konto verknüpft
werden, bevor du es in Wattfish nutzen kannst. Wattfish kann das nicht selbst:
Die verwendete Bibliothek hat dafür keine Funktion.

1. Die Hersteller-App auf einem Android-Telefon oder iPhone installieren und
   ein Konto anlegen.
2. Dort das Fahrzeug hinzufügen. Meist scannt man dazu einen QR-Code, den das
   Display im Auto anzeigt; die genauen Schritte hängen von Modell und Region ab.
3. Prüfen, ob das Auto in der Hersteller-App erscheint und seinen Status meldet.

Meldet Wattfish *In diesem Konto wurde kein Fahrzeug gefunden*, prüfe, ob das
Auto mit genau diesem Konto verknüpft ist und die Region stimmt.

### Anmelden

1. Wattfish im App-Raster starten.
2. Mit E-Mail-Adresse und Passwort deines MG-iSMART-Kontos anmelden und die
   Region wählen (MG Europa, Australien/NZ, Türkei, Brasilien oder Maxus
   Europa).
3. Enthält das Konto mehrere Fahrzeuge, eines auswählen. Bei nur einem
   Fahrzeug öffnet die App direkt dessen Seite.

**Nur eine App pro Konto:** Wattfish und die Hersteller-App können nicht
gleichzeitig mit demselben Konto angemeldet sein, die Anmeldung in der einen App
beendet die andere. Wer beide nutzen will, kann in der Hersteller-App ein
Sekundärkonto einrichten und Wattfish damit anmelden. Nutzer berichten, dass das
mit anderen Programmen funktioniert; mit Wattfish ist es nicht getestet.

Die Zugangsdaten werden nur auf dem Telefon gespeichert (siehe
[Daten und Datenschutz](#daten-und-datenschutz)).

## Bedienung

**Fahrzeugseite** – Ladestand, Reichweite und Akkubalken, darunter der Bereich
*Zugang* (Verriegeln / Entriegeln / Heckklappe öffnen). Eine Zeile darunter
sagt, ob alles geschlossen ist; offene Türen, Fenster, Heckklappe oder
Motorhaube stehen dort farbig, Antippen zeigt die Einzelheiten. Kacheln zeigen
Temperaturen, Klimaanlage, Betriebszustand, Kilometerstand und 12-V-Batterie;
nicht gemeldete Werte fehlen. Darunter zeigt ein Auto von oben den Reifendruck in
bar; die App bewertet ihn nicht, der richtige Druck steht im Auto oder
in der Betriebsanleitung. Beim Laden stehen Ladeleistung und Restzeit unter
dem Akkubalken (Werte der letzten Live-Aktualisierung); Antippen der Akkukarte
öffnet *Laden*. Nach links wischen öffnet
*Klima & Heizung*, nochmaliges Wischen nach links *Position*.
Herunterziehen-Menü: *Einstellungen*, *Position*, *Laden*,
*Klima & Heizung*, *Aktualisieren*.

Ohne Sicherheitscode zeigen *Entriegeln* und *Heckklappe öffnen* die übliche
Sailfish-Rückgängig-Leiste, sodass ein versehentliches Antippen noch
abgebrochen werden kann.

**Klima & Heizung** – Temperatur (MG4: 17–31 °C) und Gebläsestufe wählen, dann
*Starten*; läuft die Klimaanlage, stehen dort stattdessen *Stoppen* und
*Übernehmen* (für neue Werte). *Enteisen* startet die Frontscheiben-Enteisung.
Die Heizungen nutzen Auswahllisten: Sitzheizung mit Stufen (aus, 1–3),
Lenkrad- und Heckscheibenheizung mit aus/an; laufende Heizungen erscheinen in
einer warmen Farbe. Alle Bedienelemente zeigen den Zustand, den das Auto
meldet.

**Laden** – *Laden starten* (das Kabel muss angesteckt sein), *Laden stoppen* und
der im Auto eingestellte *AC-Ladestrom*. Wattfish zeigt ihn nur an: Er lässt sich
während des Ladens im Auto ändern, von der App hat ein MG4 ihn aber nicht
angenommen. Auf das Schnellladen (DC) wirkt er nicht. Nach einem Befehl liest die
App den Status bis zu zweimal und meldet einen Fehler, wenn das Auto ihn nicht
umsetzt, etwa weil die Ladestation keinen Strom liefert oder im Auto ein
Ladezeitplan eingestellt ist. Ob sich das Laden bei einem Auto aus der Ferne
starten und stoppen lässt, verrät die API nicht, deshalb bietet die App die
Knöpfe immer an.

**Position** – Karte mit dem Auto, die Koordinaten, wann sie aufgezeichnet
wurden und wie gut der GPS-Empfang war. Antippen öffnet die Karte im Vollbild,
dort lässt sie sich frei verschieben. Direkt nach dem Start der App kennt
der Server manchmal schon eine Position, aber ohne Zeitpunkt. Für die aktuelle
*Aktualisieren* wählen (weckt das Auto). In einer Tiefgarage kann die Position alt oder ungenau sein.

**Einstellungen** – Fahrzeugdaten (Name, Modell, FIN), *Fahrzeug wechseln* (bei
mehreren Autos), der [Sicherheitscode](#sicherheitscode), *Karte anzeigen*
(siehe [Daten und Datenschutz](#daten-und-datenschutz)), das optionale
[API-Protokoll](#api-protokoll), die [Kommandozeile](#kommandozeile-wattfish-cli), *Abmelden* und *Über* mit der Liste der
[Lizenzen](#lizenzen).

**Cover** – Ladestand mit Balken, Reichweite und verriegelt/entriegelt/lädt (mit
Leistung); die Cover-Aktion aktualisiert die Daten.

**Fehlermeldungen** – z. B. *Keine Verbindung zum Server* (Telefon offline),
*Das Fahrzeug ist nicht erreichbar* (Auto schläft oder hat kein Netz) oder *Das Fahrzeug hat den Befehl abgelehnt* mit dem Grund vom
Server (etwa weil eine Tür offen ist). Ist das Auto eingeschaltet
(fahrbereit, Schlüssel im Auto), lehnt es Fernbefehle wie Verriegeln oder Klima
ab; die App zeigt den *Betriebszustand* auf der Fahrzeugseite, warnt vor dem
Senden (abbrechbar) und erklärt die Ablehnung. Ausschalten lässt sich das Auto aus der Ferne
nicht, in diesem Zustand kann die App es also nicht verriegeln – im Auto
ausschalten (oder mit dem Knopf am Türgriff verriegeln); siehe
[Issue #2](https://github.com/hkirn/Wattfish-MG/issues/2). Eine solche Ablehnung
erscheint erst nach etwa 30 Sekunden, weil die SAIC-Library den Server bis zu
ihrem Zeitlimit nach dem Ergebnis fragt. Fehler erscheinen in einem Kasten oben
auf der Fahrzeug- und der Klimaseite; er bleibt stehen, bis du ihn schließt,
die nächste Aktion startest oder ein Befehl erfolgreich war. Nach mehreren Fernbefehlen hintereinander
(beim MG4 nach drei Klimastarts innerhalb von etwa 30 Minuten) sperrt das Auto
weitere Fernbefehle; die App weist dann darauf hin: Fahrzeug einmal mit dem
Schlüssel starten, ausschalten und verriegeln – danach funktionieren
Fernbefehle wieder. Läuft die Anmeldung ab, meldet sich die App automatisch neu
an; klappt das nicht (geändertes Passwort), kehrt sie zur Anmeldeseite zurück.
Befehle und Aktualisierungen laufen nacheinander ab; Abmelden bricht Laufendes ab,
nimmt einen schon gesendeten Befehl aber nicht zurück.

## Sicherheitscode

Ein optionaler Zahlencode (4–8 Ziffern) schützt die Befehle, die das Fahrzeug
öffnen: **Entriegeln** und **Heckklappe öffnen**.

- Festlegen, ändern oder entfernen unter *Einstellungen → Sicherheitscode*. Ändern
  und Entfernen erfordern den aktuellen Code.
- Ist er gesetzt, fragen diese Befehle den Code über ein Ziffernfeld ab statt
  der Rückgängig-Leiste.
- Nach dem 3. Fehlversuch ist die Eingabe 30 s gesperrt, mit jedem weiteren
  Fehlversuch doppelt so lange, höchstens 15 Minuten. Ein richtiger Code setzt
  den Zähler zurück.
- Geprüft wird der Code im Python-Backend, deshalb gelten dieselben Regeln auch
  für `wattfish-cli`. Befehle, die das Fahrzeug öffnen, sind in Timern
  grundsätzlich nicht erlaubt.
- Gespeichert wird nur ein gesalzener PBKDF2-SHA256-Hash (100 000
  Iterationen) in `security.json` (Modus 0600). Der Code bleibt beim Abmelden
  erhalten.

```bash
wattfish-cli pin set          # oder: change / clear
wattfish-cli exec '{"type": "unlock"}' --pin 1234
```

## Kommandozeile (`wattfish-cli`)

`wattfish-cli` nutzt dieselbe Konfiguration, dieselben Provider und Befehle wie
die App. Es ist zum Testen, für Skripte und (später) für Timer gedacht.

**Muss erst erlaubt werden:** Die Kommandozeile hat keinen Zugriff auf das
Passwort im geschützten Speicher der App. Melde dich in der App an und schalte
*Einstellungen → Kommandozeile → wattfish-cli erlauben* ein. Wattfish warnt dich
und speichert das Passwort dann zusätzlich in `cli-login.json` (Modus 0600),
**nur schwach verschlüsselt**: Der Schlüssel steht im öffentlichen Quellcode, das
Passwort ist also nur nicht auf den ersten Blick lesbar. Programme außerhalb der
Sandbox und jeder mit Zugriff auf Terminal oder SSH können daran kommen und damit das Auto steuern, auch ohne den
Sicherheitscode. Ausschalten oder Abmelden löscht die Datei; Kopien in Backups
bleiben. Solange es aus ist, enden `status`, `exec` und `run-schedule` mit
`password_locked`; `pin`, `log` und `schedules` funktionieren immer.

| Befehl | Zweck |
|---|---|
| `wattfish-cli status [--fresh]` | Fahrzeugstatus als JSON ausgeben; `--fresh` weckt das Auto |
| `wattfish-cli exec '<json>' [--pin CODE]` | einen Befehl ausführen |
| `wattfish-cli pin set\|change\|clear` | Sicherheitscode verwalten |
| `wattfish-cli log on\|off\|clear\|status` | [API-Protokoll](#api-protokoll) ein-/ausschalten, löschen, Pfad und Größe anzeigen |
| `wattfish-cli schedules` | gespeicherte Timer auflisten |
| `wattfish-cli run-schedule <id>` | einen gespeicherten Timer ausführen |

Regionen: `mg_eu`, `mg_au`, `mg_tr`, `mg_br`, `maxus_eu`.

Befehle für `exec`:

```json
{"type": "lock"}
{"type": "unlock"}
{"type": "tailgate"}
{"type": "climate", "on": true, "temperature_c": 21, "fan_level": 3}
{"type": "climate", "on": false}
{"type": "defrost"}
{"type": "seat_heating", "seat": "front_left", "level": 2}
{"type": "steering_wheel_heating", "on": true}
{"type": "rear_window_heating", "on": false}
{"type": "charging", "on": true}
```

Sitze: `front_left`, `front_right`, `rear_left`, `rear_right` (hinten nur
an/aus). Das Werkzeug meldet nur, dass der
Server einen Befehl angenommen hat; die Wirkung zeigt `status --fresh`.

Mit `-v` gibt das Werkzeug alle Debug-Meldungen aus, auch vollständige
Serverantworten (Fahrzeugdaten mit GPS-Position, Zugangstoken). Solche
Ausgaben nicht ungeprüft weitergeben.

## Daten und Datenschutz

Alle Daten bleiben auf dem Telefon und gehen nur an die Cloud des Herstellers –
mit einer Ausnahme, der Karte:

Die Karte auf der Seite *Position* wird von den Servern von
[OpenStreetMap](https://www.openstreetmap.org/copyright) geladen. Diese
erhalten dabei deine IP-Adresse und den angezeigten Kartenausschnitt und
erfahren so ungefähr, wo dein Auto steht (siehe
[Datenschutzerklärung](https://osmfoundation.org/wiki/Privacy_Policy) der
OpenStreetMap Foundation). Das geschieht nur, solange die Karte geöffnet ist.
Unter *Einstellungen → Karte und Datenschutz* lässt sich die Karte
ausschalten; die App zeigt dann nur Koordinaten und Alter der Position und
nimmt keinen Kontakt zu OpenStreetMap auf. Die Position wird nicht auf dem
Telefon gespeichert.

| Datei (in `~/.config/org.wattfish/wattfish/`) | Inhalt |
|---|---|
| `config.json` | Provider, Zugangsdaten ohne Passwort (Benutzername, Region), gewähltes Fahrzeug |
| `cli-login.json` | **Passwort, nur schwach verschlüsselt**, nur solange die [Kommandozeile](#kommandozeile-wattfish-cli) erlaubt ist |
| `security.json` | Hash des Sicherheitscodes und Sperrzustand |
| `schedules.json` | gespeicherte Timer |
| `preferences.json` | App-Einstellungen (API-Protokoll an/aus, Karte an/aus), bleiben beim Abmelden erhalten |

Alle Dateien werden mit Modus 0600 angelegt, der Ordner mit 0700. Die App
läuft in der Sailjail-Sandbox mit den Berechtigungen `Internet` und `Secrets`.

Solange du die Kommandozeile nicht erlaubst, steht das Passwort in keiner dieser Dateien. Es wird verschlüsselt mit
**Sailfish Secrets** gespeichert, dem geschützten Speicher des Systems, und ist
an die Gerätesperre gebunden: Nach einem Neustart des Telefons zeigt Wattfish
einen Hinweis, und nach dem Tippen auf *Freigeben* fragt das System einmal
danach. Lehnst du ab, kannst du es erneut
versuchen oder das Passwort eingeben. Lässt es sich nicht speichern, bleibst du
nur bis zum Schließen der App angemeldet; ersatzweise in eine Datei geschrieben wird es nicht.
Andere Apps weist der Dienst ab, er erkennt Apps aber nur daran, wie sie
gestartet wurden: Vor Schadsoftware außerhalb der Sandbox schützt das nicht.

**Update von 0.5.1 oder älter:** Diese Versionen haben das Passwort im Klartext
in `config.json` gespeichert. Wattfish löscht diese Datei beim ersten Start, und
du meldest dich einmal neu an; Sicherheitscode und Einstellungen bleiben
erhalten. Ältere Backups des Telefons können das Passwort noch enthalten.

**Abmelden:** *Einstellungen → Anmeldung → Abmelden* (auch im
Herunterziehen-Menü dort). Melde dich ab, bevor du Wattfish deinstallierst oder
das Konto wechselst; Deinstallieren allein löscht das gespeicherte Passwort nicht.
Abmelden löscht `config.json` und das gespeicherte Passwort; der Sicherheitscode bleibt erhalten. Ist
`security.json` beschädigt, werden Entriegeln und Heckklappe verweigert, bis du
dich ab- und wieder anmeldest. Das entfernt den Code; lege danach einen neuen fest.

Abgesehen vom optionalen [API-Protokoll](#api-protokoll) schreibt Wattfish
nur ins Systemjournal, und zwar nur, wenn die App einen Fehler anzeigt.

### API-Protokoll

Zur Fehlersuche kann Wattfish die Kommunikation mit der Fahrzeug-Bibliothek
aufzeichnen: jeden Aufruf (z. B. `unlock_vehicle`, `start_ac` mit seinen
Parametern) und was zurückkommt – das Ergebnis (bei Befehlen z. B. die Felder
`failureType` und `rvcReqSts` des Servers) oder den Fehler mit Code und
Meldung.

- Einschalten unter *Einstellungen → Protokoll* oder mit `wattfish-cli log on`.
  Es ist **standardmäßig aus**; die Einstellung bleibt beim Abmelden erhalten.
- Datei: `~/.local/share/org.wattfish/wattfish/wattfish.log` (Modus 0600), der
  private Ordner der App in der Sandbox. Mit Dateiwechsel, höchstens etwa 3 MB
  (`wattfish.log`, `.1`, `.2`).
- Bei einem fehlgeschlagenen Aufruf steht zusätzlich die Ursachenkette im
  Protokoll (Typ, Meldung und Stelle im Code), z. B. was hinter dem
  allgemeinen „failed unexpectedly“ (Rückgabecode 500) der Library steckt.
- Passwort, Token, Konto- und Benutzernamen, E-Mail-Adressen, FIN (gekürzt auf
  z. B. `LSJ…123`) und GPS-Position werden vor dem Schreiben entfernt. Ein
  Protokoll vor dem Weitergeben trotzdem kurz ansehen.
- Zum Lesen braucht es den Entwicklermodus (der Ordner ist versteckt und für
  andere Apps oder per USB nicht sichtbar):

```bash
ssh defaultuser@192.168.2.15 'tail -n 100 ~/.local/share/org.wattfish/wattfish/wattfish.log'
scp defaultuser@192.168.2.15:.local/share/org.wattfish/wattfish/wattfish.log .
```

## Architektur

```
┌──────────────────────────┐     ┌────────────────────┐
│ QML / Silica UI (qml/)   │     │ wattfish-cli       │
└────────────┬─────────────┘     └─────────┬──────────┘
             │ PyOtherSide                 │
┌────────────▼─────────────────────────────▼──────────┐
│ wattfish.backend  (asyncio-Loop im Thread, Events)   │
│ wattfish.security (Sicherheitscode)                  │
├──────────────────────────────────────────────────────┤
│ wattfish.core – markenneutral                        │
│   Modelle · Provider-Schnittstelle · Befehle · Timer │
├──────────────────────────────────────────────────────┤
│ wattfish.providers                                   │
│   saic  → saic-python-client-ng → SAIC-iSmart-Cloud  │
│   fake  → simuliertes Demo-Fahrzeug                  │
└──────────────────────────────────────────────────────┘
```

- **QML** spricht nie direkt mit einer Hersteller-Library. Es ruft Funktionen
  von `wattfish.backend` auf und bekommt Events zurück (`busy`, `loggedIn`,
  `vehicle`, `status`, `commandDone`, `error`). Fehlercodes werden in QML
  übersetzt.
- Das **Backend** erledigt alle Netzwerkarbeit in einem eigenen asyncio-Loop
  in einem Hintergrund-Thread, die Oberfläche blockiert also nie.
- **Befehle** (`core/commands.py`) sind serialisierbare Objekte. Oberfläche,
  Kommandozeile und Timer führen dieselben Objekte aus; Befehle, die das
  Fahrzeug öffnen, sind als `security_relevant` markiert.
- **Provider** übersetzen zwischen den markenneutralen Modellen und einer
  konkreten API. Nur `providers/saic/` importiert `saic_ismart_client_ng`;
  ein Unit-Test stellt das sicher.

| Pfad | Inhalt |
|---|---|
| `qml/` | Silica-Oberfläche: Seiten, Cover, Ziffernfeld-Dialog |
| `python/wattfish/core/` | Modelle, `VehicleProvider`-Schnittstelle, Fehler, Befehle, Timer |
| `python/wattfish/providers/` | Provider-Registry, Provider `saic` und `fake` |
| `python/wattfish/backend.py` | Brücke zu QML |
| `python/wattfish/cli.py` | Kommandozeilenwerkzeug |
| `python/wattfish/security.py` | Speicher für den Sicherheitscode |
| `python/wattfish/licenses.py` | Lizenzliste für die App |
| `python/vendor/` | mitgelieferte Python-Abhängigkeiten und ihre Lizenzen |
| `python/tests/` | Unit-Tests |
| `third_party/` | SAIC-Library (Git-Submodul), pycryptodome-Quellarchiv, Python-3.11-Backport |
| `tools/` | Hilfsskripte für Vendoring, Icon, Übersetzungen und Lizenzen |
| `rpm/` | RPM-Spec und Changelog |
| `deploy.sh` | RPM auf einem Telefon installieren |

> Mitarbeit mit einem KI-Coding-Agenten? [AGENTS.md](AGENTS.md) beschreibt
> Architekturregeln, Arbeitsabläufe, Fallstricke und das Entscheidungsprotokoll
> (auf Englisch).

## Weitere Marke oder API hinzufügen

1. Ein Paket `python/wattfish/providers/<name>/` mit einer Klasse anlegen, die
   von `wattfish.core.provider.VehicleProvider` erbt:

   ```python
   class MyBrandProvider(VehicleProvider):
       id = "mybrand"
       name = "My Brand Connect"

       @classmethod
       def settings_schema(cls):
           return [SettingField("username", "E-mail address", kind="email"),
                   SettingField("password", "Password", kind="password")]

       async def login(self): ...
       async def list_vehicles(self): ...
       async def get_status(self, vehicle_id, *, fresh): ...

       def capabilities(self, vehicle_id):
           return {Feature.STATUS, Feature.LOCK, Feature.CLIMATE}

       async def lock(self, vehicle_id): ...
       async def set_climate(self, vehicle_id, request): ...
   ```

2. In `python/wattfish/providers/__init__.py` (`_PROVIDERS`) eintragen.
3. Fehler der Library auf `wattfish.core.errors` abbilden (`AuthError`,
   `VehicleUnreachableError`, `RequestRejectedError`, …).
4. Die Abhängigkeiten über `tools/vendor.sh` mitliefern.

Das Anmeldeformular entsteht aus `settings_schema()`, und die Oberfläche zeigt
nur die Funktionen aus `capabilities()`. Nicht umgesetzte Befehle lösen
standardmäßig `NotSupportedError` aus. Backend, Kommandozeile und QML brauchen
keine Änderung. Sind mehrere Provider registriert, zeigt die Anmeldeseite eine
Dienstauswahl.

## Aus dem Quellcode bauen

```bash
git clone --recursive <repository-url> wattfish
cd wattfish
# (falls ohne --recursive geklont)
git submodule update --init

mkdir -p build-aarch64 && cd build-aarch64
sfdk -c target=SailfishOS-5.1.0.11-aarch64 build ..
# RPM: build-aarch64/RPMS/wattfish-<version>-1.aarch64.rpm
```

Für den Emulator das Target `i486` verwenden (`build-i486`). Der Qt Creator des
SDK kann `wattfish.pro` ebenfalls öffnen.

Beim Bauen des RPM

- kopiert `tools/build_saic.py` die SAIC-Library aus dem Submodul und wendet
  den Python-3.11-Backport an,
- wird pycryptodome (C-Erweiterung für AES) aus
  `third_party/pycryptodome-*.tar.gz` für das Zielgerät kompiliert,
- werden die Übersetzungen kompiliert und alle Lizenztexte eingesammelt.

## Testen

**Unit-Tests (auf dem PC)**

```bash
pip install pytest pycryptodome
cd python && python3 -m pytest tests
```

Die Tests decken Core, Sicherheitscode, den Event-Ablauf im Backend, die
Kommandozeile und das SAIC-Mapping mit nachgebildeter Library ab – ohne Netz
und ohne Auto.

**Demo-Fahrzeug** – App oder Kommandozeile mit `WATTFISH_DEMO=1` starten; dann
gibt es zusätzlich den Dienst „Demo-Fahrzeug“ mit einem simulierten Auto
(jeder Benutzername funktioniert, das Passwort `wrong` simuliert eine
fehlgeschlagene Anmeldung). `WATTFISH_DEMO_DELAY` legt die simulierte
Befehlsdauer in Sekunden fest.

**Auf dem Telefon** – solange [`wattfish-cli`](#kommandozeile-wattfish-cli) in den Einstellungen erlaubt ist:

```bash
wattfish-cli status            # zwischengespeicherte Werte vom Server
wattfish-cli status --fresh    # weckt das Auto auf
```

Log-Ausgaben der App (sie schreibt nur ins Journal, wenn sie einen Fehler
anzeigt; die Einträge können unter dem Namen des Boosters stehen, deshalb nach
dem Text filtern):

```bash
devel-su journalctl -b --no-pager | grep -iE "wattfish|sailfish-qml|python" | tail -50
```

## Screenshots für diese README

Die Bilder in `docs/screenshots/` (`vehicle.png`, `tyres.png`, `climate.png`,
`position.png`, `settings.png`, `cover.png`) stammen vom Telefon: *Lauter* und *Leiser*
gleichzeitig drücken; Sailfish OS speichert den Screenshot unter
`~/Pictures/Screenshots/`. Kopieren z. B. mit

```bash
scp defaultuser@192.168.2.15:Pictures/Screenshots/<datei>.png docs/screenshots/vehicle.png
```

Vor dem Commit auf etwa 540 px Breite verkleinern und keine persönlichen Daten
veröffentlichen: die FIN auf der Einstellungsseite überdecken (weichgezeichnete
Schrift lässt sich rekonstruieren) und bedenken, dass die Positionsseite den
Standort des Autos zeigt. Das Demo-Fahrzeug (`WATTFISH_DEMO=1`) ist eine
Alternative ohne echte Daten.

## Übersetzungen und Icon

- Die Texte der Oberfläche sind englische Quelltexte (`qsTr`), Deutsch liegt in
  `translations/wattfish-de.ts`. Der Build aktualisiert die `.ts`-Dateien mit
  `lupdate`; deutsche Texte in `tools/translations_de.py` ergänzen und das
  Skript ausführen.
- Das App-Icon folgt den
  [Icon-Vorgaben von Sailfish OS](https://sailfishos.org/design/icons/):
  Grundform mit einer eckigen Ecke, randlos, diagonaler Farbverlauf und ein
  flaches Motiv innerhalb der eingerückten Hilfslinie. Es wird mit
  `python3 tools/make_icons.py` (braucht Pillow) in 86, 108, 128 und 172 px
  erzeugt.

## Drittanbieter-Library und Python 3.11

Der SAIC-Client ist als Git-Submodul in `third_party/saic-python-client-ng`
eingebunden, auf einen Release-Tag festgelegt und wird nie verändert. Sailfish
OS 5.x bringt Python 3.11 mit, die Library verlangt 3.12 – nutzt aber als
einzige 3.12-Neuerung die PEP-695-Generics-Syntax in `api/base.py`.
`third_party/patches/py311_backport.py` schreibt diese in der Build-Kopie um
und prüft alle Dateien gegen die Python-3.11-Grammatik.

Auf ein neues Release wechseln:

```bash
git -C third_party/saic-python-client-ng fetch --tags
git -C third_party/saic-python-client-ng checkout <tag>
git add third_party/saic-python-client-ng
```

Danach die Abhängigkeiten in `tools/vendor.sh` mit der `pyproject.toml` der
Library abgleichen, `./tools/vendor.sh` ausführen und die Tests laufen lassen.

Die übrigen Abhängigkeiten sind reine Python-Wheels, die `tools/vendor.sh`
nach `python/vendor/` entpackt (feste Versionen, Lizenzen werden übernommen).

## Ausblick

- **Timer für Klima und Heizung** – Datenmodell (`core/schedule.py`),
  Speicherung und der Ausführer ohne Oberfläche (`wattfish-cli run-schedule`)
  sind vorhanden; es fehlen die Oberfläche und die Ausführung (fahrzeugseitige
  Timer, wo unterstützt, sonst ein systemd-User-Timer oder Sailfish `timed`
  auf dem Telefon).
- Laden: Zeitplan, Verriegelung des Ladesteckers, Ziel-Ladestand
- Fahrzeug finden (Hupe/Licht)
- Weitere Marken über zusätzliche Provider

## Lizenzen

Wattfish ist freie Software unter der [MIT-Lizenz](LICENSE).

Mitgelieferter Fremdcode behält seine eigene Lizenz. Alle Lizenztexte werden
mit der App unter `/usr/share/wattfish/python/vendor/LICENSES/<paket>/`
installiert und sind in der App unter *Einstellungen → Lizenzen* einsehbar.

| Library | Version | Zweck | Lizenz |
|---|---|---|---|
| saic-python-client-ng | 0.16.0 | Client für die SAIC-iSmart-API | MIT |
| httpx | 0.28.1 | HTTP-Client | BSD-3-Clause |
| httpcore | 1.0.9 | HTTP-Transport für httpx | BSD-3-Clause |
| h11 | 0.16.0 | HTTP/1.1-Protokoll | MIT |
| anyio | 4.16.0 | asynchrone Ein-/Ausgabe für httpx | MIT |
| idna | 3.20 | internationale Domainnamen | BSD-3-Clause |
| certifi | 2026.11.20 | CA-Zertifikate von Mozilla | MPL-2.0 |
| typing_extensions | 4.16.0 | Typ-Hilfen für ältere Python-Versionen | PSF-2.0 |
| tenacity | 9.2.1 | Wiederholungslogik | Apache-2.0 |
| dacite | 1.9.3 | Umwandlung in Dataclasses | MIT |
| pycryptodome | 3.24.1 | AES-Verschlüsselung | BSD-2-Clause / Public Domain |

`tools/vendor.sh` sammelt die Lizenzdateien der Wheels automatisch ein
(`tools/collect_licenses.py`); die von pycryptodome und der SAIC-Library werden
beim Bauen des RPM ergänzt.

Aus dem System genutzt, aber nicht mitgeliefert: Python, PyOtherSide, Qt
(inkl. QtLocation), Sailfish Silica und libsailfishapp.

Kartendaten © [OpenStreetMap-Mitwirkende](https://www.openstreetmap.org/copyright),
verfügbar unter der Open Database License (auch in der App unter
*Einstellungen → Lizenzen* aufgeführt).

## Autor

Holger Kirn – [hkirn.github.io](https://hkirn.github.io)
