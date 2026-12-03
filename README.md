# Wattfish

Inoffizielle Sailfish-OS-App zur Fernsteuerung von MG-Fahrzeugen (SAIC iSmart):
Akku/Reichweite und Fahrzeugstatus, Ver-/Entriegeln, Heckklappe, Klima,
Enteisen, Sitz-, Lenkrad- und Heckscheibenheizung.

Silica-QML-Oberfläche + Python-Backend über PyOtherSide. Die SAIC-API wird über
[saic-python-client-ng](https://github.com/SAIC-iSmart-API/saic-python-client-ng)
(MIT) angesprochen – gekapselt hinter einer markenneutralen Provider-Schnittstelle.

## Architektur

```
QML (qml/)  ──PyOtherSide──>  wattfish.backend  ──>  core.commands / core.provider
                                    │                     ▲
wattfish-cli (Timer, Tests)  ─────────┘          providers/saic  (einziger Ort mit saic_ismart_client_ng)
                                               providers/fake  (Demo-Fahrzeug, WATTFISH_DEMO=1)
```

| Pfad | Inhalt |
|---|---|
| `python/wattfish/core/models.py` | neutrale Datentypen (`VehicleStatus`, `Feature`, `Seat`, `ClimateLimits` …) |
| `python/wattfish/core/provider.py` | abstrakte `VehicleProvider`-Schnittstelle |
| `python/wattfish/core/commands.py` | Befehle als serialisierbare Objekte (UI und Timer nutzen dieselben) |
| `python/wattfish/core/schedule.py` | Timer-Modell, `ScheduleStore`, `ScheduleBackend` (Vorbereitung Zeitschaltung) |
| `python/wattfish/providers/` | Registry + Provider (`saic`, `demo`) |
| `python/wattfish/backend.py` | Brücke zu QML (asyncio-Loop im Hintergrund-Thread, Events an QML) |
| `python/wattfish/cli.py` | `wattfish-cli` – Headless-Zugriff (Login, Status, Befehle, Timer) |
| `third_party/saic-python-client-ng/` | Git-Submodul der SAIC-Library (fester Tag, unverändert) |
| `python/vendor/` | gebündelte Abhängigkeiten der Library (httpx, tenacity, dacite …) |

**Neue Marke/API:** Paket unter `python/wattfish/providers/<name>/` anlegen,
`VehicleProvider` implementieren, in `providers/__init__.py` eintragen. Backend,
CLI und QML bleiben unverändert; die UI blendet Funktionen anhand von
`capabilities()` ein/aus und baut das Login-Formular aus `settings_schema()`.

**Zeitschaltung (geplant):** Ein `Schedule` enthält Befehlsobjekte. Ausgeführt
wird er entweder fahrzeugseitig (`Feature.CLIMATE_SCHEDULE`) oder auf dem
Telefon per systemd-User-Timer/`timed`, der `wattfish-cli run-schedule <id>`
aufruft. Modell, Speicherung und CLI-Runner sind vorhanden; UI und
`ScheduleBackend`-Implementierungen fehlen noch.

## Sicherheitscode

Optionaler numerischer Code (4–8 Ziffern), festgelegt unter Einstellungen →
Sicherheit. Ist er gesetzt, fragen Entriegeln und Heckklappe öffnen ihn ab
(statt der Rückgängig-Leiste). Geprüft wird im Python-Backend
(`python/wattfish/security.py`), also auch für `wattfish-cli`; Befehle mit
`security_relevant = True` sind in Timern grundsätzlich verboten.

- Gespeichert nur als gesalzener PBKDF2-Hash in `security.json` (Modus 0600).
- Ab dem 3. Fehlversuch Sperre: 30 s, dann jeweils verdoppelt, max. 15 min.
- Ändern/Entfernen erfordert den aktuellen Code; er bleibt beim Abmelden erhalten.

```bash
wattfish-cli pin set        # bzw. change / clear
wattfish-cli exec '{"type": "unlock"}' --pin 1234
```

## Python 3.11

Sailfish OS 5.x hat Python 3.11, die Library verlangt 3.12 – genutzt wird aber
nur PEP-695-Syntax in `api/base.py`. Das Submodul bleibt unverändert:
`tools/build_saic.py` kopiert die Library beim Bauen (RPM-Spec und Host-Tests)
und wendet `third_party/patches/py311_backport.py` auf die Kopie an, das
alle Dateien gegen die 3.11-Grammatik prüft.

## Library-Submodul

```bash
# nach dem Klonen
git submodule update --init

# auf eine neue Version wechseln (Tags siehe git -C third_party/saic-python-client-ng tag)
git -C third_party/saic-python-client-ng fetch --tags
git -C third_party/saic-python-client-ng checkout 0.17.0
git add third_party/saic-python-client-ng
```

Danach Abhängigkeiten in `tools/vendor.sh` mit der `pyproject.toml` der
Library abgleichen, `./tools/vendor.sh` ausführen, Tests laufen lassen.

## Entwicklung

```bash
# Repository samt Library-Submodul klonen
git clone --recursive <repo-url>

# Abhängigkeiten der Library neu holen (Versionen in tools/vendor.sh)
./tools/vendor.sh

# Unit-Tests auf dem Host (pycryptodome + pytest werden benötigt)
cd python && python3 -m pytest tests

# RPM bauen
mkdir -p build-aarch64 && cd build-aarch64
sfdk -c target=SailfishOS-5.1.0.11-aarch64 build ..

# Icons neu rendern / Übersetzungen eintragen
python3 tools/make_icons.py
python3 tools/translations_de.py
```

pycryptodome wird im RPM-Build aus `third_party/pycryptodome-*.tar.gz` für das
Ziel kompiliert.

Demo-Fahrzeug ohne Cloud (z. B. im Emulator): App mit `WATTFISH_DEMO=1` starten.

## Installation auf dem Gerät mit deploy.sh

```bash
./deploy.sh                      # neuestes RPM aus build-aarch64/RPMS/
./deploy.sh pfad/zu/wattfish.rpm # bestimmtes RPM
```

Das Skript fragt die IP (Vorgabe `192.168.2.15`), kopiert das RPM per SCP,
installiert es mit `devel-su pkcon install-local` und löscht das RPM danach
wieder vom Gerät – auch wenn die Installation fehlschlägt. Das
Entwicklermodus-Passwort wird zweimal eingegeben: einmal für SSH (eine
gemeinsame Verbindung für alle Schritte) und einmal für `devel-su`.
Anschließend übernimmt `wattfish-cli migrate` ggf. die Daten der früheren MG4App.

## Umstieg von MG4App (≤ 0.2.0)

Die App hieß bis Version 0.2.0 „MG4App“. Das RPM `wattfish` ersetzt das alte
Paket `mg4app` automatisch (`Obsoletes`). Login-Daten, Sicherheitscode und
Timer liegen jetzt in `~/.config/org.wattfish/wattfish/`; `wattfish-cli migrate`
kopiert sie einmalig aus `~/.config/org.mg4app/mg4app/` (deploy.sh macht das
automatisch, der alte Ordner bleibt unverändert und kann danach gelöscht werden).

## Installation auf dem Gerät (SCP + Konsole, manuell)

Voraussetzung: Auf dem Telefon ist der Entwicklermodus aktiv
(Einstellungen → Entwicklerwerkzeuge), „Remote-Verbindung“ eingeschaltet und
ein Passwort gesetzt. Die IP steht ebenfalls dort (per USB meist `192.168.2.15`,
sonst die WLAN-Adresse).

```bash
# 1. RPM auf das Telefon kopieren
scp build-aarch64/RPMS/wattfish-0.2.0-1.aarch64.rpm defaultuser@192.168.2.15:/home/defaultuser/

# 2. Per SSH anmelden
ssh defaultuser@192.168.2.15

# 3. Auf dem Telefon als root installieren (devel-su fragt nach dem Entwicklerpasswort);
#    fehlende Abhängigkeiten wie PyOtherSide holt pkcon aus den Jolla-Repositories
devel-su pkcon -y install-local /home/defaultuser/wattfish-0.2.0-1.aarch64.rpm
```

Update: neues RPM kopieren und denselben `pkcon install-local`-Befehl erneut
ausführen (vorher die Versionsnummer in `rpm/wattfish.spec` erhöhen).

Prüfen bzw. deinstallieren (auf dem Telefon):

```bash
rpm -q wattfish
devel-su pkcon remove wattfish
```

Logausgaben der App beim Testen ansehen (auf dem Telefon):

```bash
devel-su journalctl -f | grep -E "sailfish-qml|wattfish"
```

## Erster Test auf dem Gerät

```bash
wattfish-cli login --username du@example.com --region mg_eu
wattfish-cli status            # zwischengespeicherte Werte
wattfish-cli status --fresh    # weckt das Auto
```

Die Zugangsdaten liegen in `~/.config/org.wattfish/wattfish/config.json` (Modus 0600).
