# Wattfish

**English** · [Deutsch](README.de.md)

Wattfish is an unofficial [Sailfish OS](https://sailfishos.org) app to remote
control connected cars from your phone. The first supported backend is the
**SAIC iSmart** cloud used by **MG** (e.g. MG4 Electric) and Maxus vehicles.

The app is written in QML with Sailfish Silica for the user interface and
Python for the logic, connected through
[PyOtherSide](https://github.com/thp/pyotherside). The SAIC API is accessed via
[saic-python-client-ng](https://github.com/SAIC-iSmart-API/saic-python-client-ng),
hidden behind a brand-neutral provider interface so that other brands or APIs
can be added later.

**Website:** [hkirn.github.io](https://hkirn.github.io) ·
**Downloads:** [Releases](https://github.com/hkirn/Wattfish-MG/releases) ·
**Quick guide (German):** [Kurzanleitung](docs/Kurzanleitung.md)

> **Disclaimer:** Wattfish is not affiliated with, endorsed or supported by
> SAIC Motor, MG or Jolla. It uses an unofficial API that may change at any
> time. Use at your own risk – especially for commands that open the vehicle.

---

## Screenshots

| Vehicle | Tyre pressure | Climate & heating | Position | Settings | Cover |
|:---:|:---:|:---:|:---:|:---:|:---:|
| <img src="docs/screenshots/vehicle.png" width="200" alt="Vehicle page: state of charge, range, access buttons and tiles with further values"> | <img src="docs/screenshots/tyres.png" width="200" alt="Vehicle page scrolled down: car seen from above with the pressure of each tyre"> | <img src="docs/screenshots/climate.png" width="200" alt="Climate and heating: temperature, fan speed, start, defrost and heaters"> | <img src="docs/screenshots/position.png" width="200" alt="Position: map with the vehicle, time and GPS reception (coordinates covered)"> | <img src="docs/screenshots/settings.png" width="200" alt="Settings: vehicle, security code, map and privacy"> | <img src="docs/screenshots/cover.png" width="200" alt="App cover on the home screen with state of charge, battery bar and range"> |

*Taken on a Sailfish OS phone with a real MG4 Electric (German UI; the VIN is
pixelated).*

---

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Getting started](#getting-started)
- [Using the app](#using-the-app)
- [Security code](#security-code)
- [Command line (`wattfish-cli`)](#command-line-wattfish-cli)
- [Data and privacy](#data-and-privacy) · [API log](#api-log)
- [Architecture](#architecture)
- [Adding another brand or API](#adding-another-brand-or-api)
- [Building from source](#building-from-source)
- [Testing](#testing)
- [Translations and icon](#translations-and-icon)
- [Third-party library and Python 3.11](#third-party-library-and-python-311)
- [Roadmap](#roadmap)
- [Licenses](#licenses)
- [Author](#author)

---

## Features

| Area | What you can do |
|---|---|
| **Status** | State of charge, electric range, charging power and remaining time, central locking, doors, windows, tailgate, bonnet, interior and outside temperature, odometer, 12 V battery, tyre pressure, charging/plugged-in state |
| **Access** | Lock, unlock, open tailgate – unlock and tailgate optionally protected by a [security code](#security-code) |
| **Climate** | Start/stop climate with target temperature and fan speed, windscreen defrost |
| **Heating** | Front seat heating (levels), rear seat heating (on/off, if available), steering wheel and rear window heating |
| **Charging** | Start and stop charging (confirmed on an MG4), show the AC current limit set in the car |
| **Position** | Last known GPS position with its age and reception, OpenStreetMap map (can be switched off), open in a map app, copy coordinates |
| **Cover** | State of charge, range, charging power and lock state on the Sailfish cover, with a refresh action |
| **Misc** | English and German UI, portrait and landscape, demo vehicle for testing without a car, headless command line tool |

Functions the vehicle does not support are hidden automatically.

Commands go through the manufacturer's cloud and wake up the car, so they can
take up to about 30 seconds. The app first shows the last values stored on the
server (cheap, does not wake the car); pull down and choose *Refresh* to fetch
live data. When you bring the app back to the foreground, it takes over newer
values from the server (at most once a minute, does not wake the car either);
outdated values the server does not store, such as charging power and interior
temperature, then disappear until the next *Refresh*. After a command the app shows the new state right away if the
car's reply contains it; otherwise it reads the live status – also when the
command reported an error, because the car may have executed it anyway (the server sometimes answers with an error 500 although the car
switched). If the status then shows the requested state, the command counts as
successful and no error is shown. Only live data counts for this: values stored
on the server may be older than the command.

Verified on a real MG4 Electric: status, climate (target temperature), seat
heating and charging power.

## Requirements

**On the phone**

- Sailfish OS 5.x (built with the SDK for 5.1, tested on a Jolla Phone
  with 5.2, aarch64)
- An account in the manufacturer's app (MG iSMART) with the car **linked to
  it** (see [Link the car first](#link-the-car-first))
- Developer mode for installing the RPM (Settings → Developer tools)

Runtime dependencies (`pyotherside-qml-plugin-python3-qt5`, Python 3,
Silica, QtLocation with its OpenStreetMap plugin, Sailfish Secrets) come from the Jolla repositories and are pulled in automatically by
`pkcon`.

**For building**

- [Sailfish SDK](https://docs.sailfishos.org/Tools/Sailfish_SDK/) with the
  `sfdk` command line tool and the SailfishOS 5.1 build targets
- `git`, `python3` (≥ 3.10) with `pip`; for host tests additionally `pytest`
  and `pycryptodome`; for re-rendering the icon `Pillow`

## Installation

### With `deploy.sh` (recommended)

Enable *Remote connection* in the phone's developer mode and set a password.
The phone's IP address is shown there as well (`192.168.2.15` over USB).

```bash
./deploy.sh                          # newest RPM from build-aarch64/RPMS/
./deploy.sh path/to/wattfish.rpm     # a specific RPM
```

The script asks for the IP address, then

1. copies the RPM to the phone via `scp`,
2. installs it with `devel-su pkcon install-local`,
3. removes the RPM from the phone again – also if the installation failed.

You enter the developer mode password twice: once for SSH (one shared
connection is used for all steps) and once for `devel-su`.

### Manually

```bash
scp build-aarch64/RPMS/wattfish-<version>-1.aarch64.rpm defaultuser@192.168.2.15:
ssh defaultuser@192.168.2.15
devel-su pkcon -y install-local wattfish-<version>-1.aarch64.rpm
rm wattfish-<version>-1.aarch64.rpm
```

To update, increase the version in `rpm/wattfish.spec`, rebuild and install the
new RPM the same way. Check or remove the installation on the phone with:

```bash
rpm -q wattfish
devel-su pkcon remove wattfish
```

## Getting started

### Link the car first

The car must be linked to your account with the **manufacturer's app** (MG
iSMART) before you can use it in Wattfish. Wattfish cannot do this itself: the
library it uses has no function for it.

1. Install the manufacturer's app on an Android phone or iPhone and create an
   account.
2. Add the vehicle in that app. Usually you scan a QR code shown on the car's
   infotainment screen; the exact steps depend on model and region.
3. Check that the car appears in the manufacturer's app and reports its status.

If Wattfish reports *No vehicle found in this account*, check that the car is
linked to exactly this account and that you chose the right region.

### Log in

1. Start Wattfish from the app grid.
2. Log in with the e-mail address and password of your MG iSMART account and
   choose your region (MG Europe, Australia/NZ, Turkey, Brazil or Maxus Europe).
3. If the account contains several vehicles, pick one. With a single vehicle
   the app opens its page directly.

**One app per account:** Wattfish and the manufacturer's app cannot be logged in
with the same account at the same time; logging in to one ends the login of the
other. If you want to use both, you can set up a secondary account in the
manufacturer's app and log in to Wattfish with it. Users report that this works
with other programs; it has not been tested with Wattfish.

The credentials are stored on the phone only (see
[Data and privacy](#data-and-privacy)).

## Using the app

**Vehicle page** – state of charge, range and battery bar, followed by the
*Access* section (lock / unlock / open tailgate). Below it one line tells
whether everything is closed; open doors, windows, tailgate or bonnet are
listed there in colour, tap the line for the details. Tiles show temperatures,
climate, power state, odometer and 12 V battery; values the car has not
reported are left out. Below them a car seen from above shows the tyre
pressures in bar; the app does not judge them, the right pressure is stated in the car
or its manual. While charging, the charging power and the remaining
time are shown below the battery bar (values of the last live refresh); tap the
battery card to open *Charging control*. Swipe left to open *Climate & heating*, swipe left
again for *Position*. Pull-down menu: *Settings*, *Position*,
*Charging control*, *Climate & heating*, *Refresh*.

Without a security code, *Unlock* and *Open tailgate* show the usual Sailfish
remorse timer, so an accidental tap can still be cancelled.

**Climate & heating** – choose temperature (MG4: 17–31 °C) and fan speed, then
*Start*; while the climate control is running, *Stop* and *Apply* (for new
values) are shown instead. *Defrost* starts the windscreen defrost. Heaters
use selection lists: seat heating with levels (off, 1–3), steering wheel and
rear window heating with off/on; running heaters are shown in a warm colour.
All controls show the state reported by the car.

**Charging control** – *Start charging* (the cable has to be plugged in), *Stop
charging* and the *AC current limit* set in the car. Wattfish only shows the
limit: it can be changed in the car while charging, but an MG4 did not accept it
from the app. It has no effect on DC fast charging. After a command the app reads
the status up to twice and reports an error if the car does not follow it, for
instance because the charger supplies no power or a charging schedule is set in
the car. The API does not tell whether a car can be started and stopped
remotely, so the buttons are always offered.

**Position** – a map with the vehicle, the coordinates, when they were
recorded and how good the GPS reception was. Tap the map for a full-screen
version that can be moved freely. Right after starting
the app the server sometimes already knows a position, but without its time. For
the current one choose *Refresh* (wakes up the car). In an
underground car park the position may be old or inaccurate.

**Settings** – vehicle details (name, model, VIN), *Change vehicle* (with
several cars), the [security code](#security-code), *Show map* (see
[Data and privacy](#data-and-privacy)), the optional
[API log](#api-log), the [command line](#command-line-wattfish-cli), *Log out* and *About* with the list of
[licenses](#licenses).

**Cover** – state of charge with a bar, range and locked/unlocked/charging (with power);
the cover action refreshes the data.

**Error messages** – e.g. *No connection to the server* (phone offline), *The
vehicle could not be reached* (car asleep or without network) or *The vehicle rejected the command* followed by the server's reason
(for instance a door is open). While the car is switched on (ready, key
inside) it refuses remote commands such as locking or climate; the app shows
the *Power state* on the vehicle page, warns before sending (cancellable) and
explains the rejection. The car cannot be switched off remotely, so it cannot
be locked from the app in this state – switch it off in the car (or lock it
with the button on the door handle); see
[issue #2](https://github.com/hkirn/Wattfish-MG/issues/2). Such a rejection
only appears after about 30 seconds, because the SAIC library keeps polling
the server for the result until its time limit. Errors appear in a box at the top of the
vehicle and climate page; it stays until you close it, start the next action
or a command succeeds. After several remote commands in a row (seen on
the MG4 after three climate starts within about 30 minutes) the car blocks
further remote commands; the app then says so: start the vehicle once with the
key, switch it off and lock it – afterwards remote commands work again.
If the login expires, the app logs in again automatically; if that fails
(changed password) it returns to the login page. Commands and refreshes run one
after the other; logging out aborts what is still running, but a command already
sent is not taken back.

## Security code

An optional numeric code (4–8 digits) protects the commands that open the
vehicle: **unlock** and **open tailgate**.

- Set, change or remove it under *Settings → Security code*. Changing and removing
  require the current code.
- When set, those commands ask for the code on a keypad instead of the remorse
  timer.
- After the 3rd wrong attempt the code is locked for 30 s, doubling with every
  further wrong attempt up to 15 minutes. A correct code resets the counter.
- The code is checked in the Python backend, so the same rules apply to
  `wattfish-cli`. Commands that open the vehicle are never allowed in timers.
- It is stored only as a salted PBKDF2-SHA256 hash (100 000 iterations) in
  `security.json` (mode 0600) and survives logging out.

```bash
wattfish-cli pin set          # or: change / clear
wattfish-cli exec '{"type": "unlock"}' --pin 1234
```

## Command line (`wattfish-cli`)

`wattfish-cli` uses the same configuration, providers and commands as the app.
It is meant for testing, scripting and (later) timers.

**Has to be allowed first:** the command line has no access to the password in
the app's protected storage. Log in with the app and switch on *Settings →
Command line → Allow wattfish-cli*. Wattfish warns you and then additionally
stores the password in `cli-login.json` (mode 0600), **only weakly encrypted**:
the key is part of the public source code, which merely keeps the password from
being readable at a glance. Programs outside the sandbox and anyone with access
to the terminal or SSH can get the password
and control the car with it, also without the security code. Switching it off or
logging out deletes the file; copies in backups remain. While it is off,
`status`, `exec` and `run-schedule` end with `password_locked`; `pin`, `log` and
`schedules` always work.

| Command | Purpose |
|---|---|
| `wattfish-cli status [--fresh]` | print the vehicle status as JSON; `--fresh` wakes the car |
| `wattfish-cli exec '<json>' [--pin CODE]` | run a command |
| `wattfish-cli pin set\|change\|clear` | manage the security code |
| `wattfish-cli log on\|off\|clear\|status` | switch the [API log](#api-log) on/off, delete it, show path and size |
| `wattfish-cli schedules` | list stored timers |
| `wattfish-cli run-schedule <id>` | execute a stored timer |

Regions: `mg_eu`, `mg_au`, `mg_tr`, `mg_br`, `maxus_eu`.

Commands for `exec`:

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

Seats: `front_left`, `front_right`, `rear_left`, `rear_right` (rear seats are
on/off only). The tool only reports that the
server accepted a command; check the effect with `status --fresh`.

With `-v` the tool prints all debug messages, including complete server
responses (vehicle data with GPS position, access token). Do not share such
output unchecked.

## Data and privacy

All data stays on the phone and is only sent to the manufacturer's cloud –
with one exception, the map:

The map on the *Position* page is loaded from the servers of
[OpenStreetMap](https://www.openstreetmap.org/copyright). They receive your IP
address and the map section shown, and so learn roughly where your vehicle is
(see the [privacy policy](https://osmfoundation.org/wiki/Privacy_Policy) of
the OpenStreetMap Foundation). This only happens while the map is open. Under
*Settings → Map and privacy* you can switch the map off; the app then shows
only the coordinates and their age and does not contact OpenStreetMap. The
position is not stored on the phone.

| File (in `~/.config/org.wattfish/wattfish/`) | Content |
|---|---|
| `config.json` | provider, login data without password (user name, region), selected vehicle |
| `cli-login.json` | **password, only weakly encrypted**, only while the [command line](#command-line-wattfish-cli) is allowed |
| `security.json` | hash of the security code and lockout state |
| `schedules.json` | stored timers |
| `preferences.json` | app preferences (API log on/off, map on/off), kept on logout |

All files are created with mode 0600, the directory with 0700. The app runs
inside the Sailjail sandbox with the permissions `Internet` and `Secrets`.

Unless you allow the command line, the password is not in any of these files. It is stored encrypted with
**Sailfish Secrets**, the system's protected storage, and is bound to the device
lock: after a restart of the phone Wattfish shows a hint, and after you tap
*Release* the system asks for it once. If you decline, you can try again or enter the password. If it cannot
be stored, you stay logged in only until you close the app; it is not written
to a file instead. Other apps are refused by the service, but it identifies apps
only by the way they are started: this does not protect against malware running
outside the sandbox.

**Update from 0.5.1 or older:** these versions stored the password in plain text
in `config.json`. Wattfish deletes that file at the first start and you log in
again once; the security code and the preferences are kept. Older backups of the
phone may still contain the password.

**Logging out:** *Settings → Login → Log out* (also in the pull-down menu there).
Do this before uninstalling Wattfish or switching to another account;
uninstalling alone does not delete the stored password.
Logging out deletes `config.json` and the stored password; the security code is kept. If `security.json`
is damaged, unlocking and opening the tailgate are refused until you log out and
in again, which removes the code; then set a new one.

Apart from the optional [API log](#api-log), Wattfish writes to the system
journal only when it shows an error.

### API log

For troubleshooting, Wattfish can record the communication with the vehicle
library: every call (e.g. `unlock_vehicle`, `start_ac` with its parameters)
and what comes back – the result (e.g. the server's `failureType` and
`rvcReqSts` for commands) or the error with code and message.

- Switch it on under *Settings → Log* or with `wattfish-cli log on`. It is
  **off by default**; the setting is kept on logout.
- File: `~/.local/share/org.wattfish/wattfish/wattfish.log` (mode 0600), the
  app's private folder inside the sandbox. Rotating, at most about 3 MB
  (`wattfish.log`, `.1`, `.2`).
- For a failed call the log also lists the chain of causes (type, message
  and source location), e.g. what lies behind the library's generic
  "failed unexpectedly" (return code 500).
- Password, tokens, account and user names, e-mail addresses, VIN (shortened
  to e.g. `LSJ…123`) and GPS position are removed before writing. Still check
  a log before you share it.
- Reading it requires developer mode (the folder is hidden and not visible to
  other apps or over USB):

```bash
ssh defaultuser@192.168.2.15 'tail -n 100 ~/.local/share/org.wattfish/wattfish/wattfish.log'
scp defaultuser@192.168.2.15:.local/share/org.wattfish/wattfish/wattfish.log .
```

## Architecture

```
┌──────────────────────────┐     ┌────────────────────┐
│ QML / Silica UI (qml/)   │     │ wattfish-cli       │
└────────────┬─────────────┘     └─────────┬──────────┘
             │ PyOtherSide                 │
┌────────────▼─────────────────────────────▼──────────┐
│ wattfish.backend  (asyncio loop in a thread, events) │
│ wattfish.security (security code)                    │
├──────────────────────────────────────────────────────┤
│ wattfish.core – brand-neutral                        │
│   models · provider interface · commands · schedule  │
├──────────────────────────────────────────────────────┤
│ wattfish.providers                                   │
│   saic  → saic-python-client-ng → SAIC iSmart cloud  │
│   fake  → simulated demo vehicle                     │
└──────────────────────────────────────────────────────┘
```

- **QML** never talks to a vendor library. It calls functions of
  `wattfish.backend` and receives events (`busy`, `loggedIn`, `vehicle`,
  `status`, `commandDone`, `error`). Error codes are translated in QML.
- **Backend** runs all network work on its own asyncio loop in a background
  thread, so the UI never blocks.
- **Commands** (`core/commands.py`) are serialisable objects. The UI, the CLI
  and timers all execute the same objects; commands that open the vehicle are
  flagged `security_relevant`.
- **Providers** translate between the brand-neutral models and a concrete
  API. Only `providers/saic/` imports `saic_ismart_client_ng`; a unit test
  enforces this.

| Path | Content |
|---|---|
| `qml/` | Silica UI: pages, cover, keypad dialog |
| `python/wattfish/core/` | models, `VehicleProvider` interface, errors, commands, schedules |
| `python/wattfish/providers/` | provider registry, `saic` and `fake` providers |
| `python/wattfish/backend.py` | bridge to QML |
| `python/wattfish/cli.py` | command line tool |
| `python/wattfish/security.py` | security code store |
| `python/wattfish/licenses.py` | license list shown in the app |
| `python/vendor/` | bundled pure-Python dependencies + their licenses |
| `python/tests/` | unit tests |
| `third_party/` | SAIC library (git submodule), pycryptodome sdist, Python 3.11 backport |
| `tools/` | vendoring, icon, translation and license helper scripts |
| `rpm/` | RPM spec and changelog |
| `deploy.sh` | install the RPM on a phone |

> Contributing with an AI coding agent? See [AGENTS.md](AGENTS.md) for the
> architecture rules, workflows, pitfalls and the decision log.

## Adding another brand or API

1. Create a package `python/wattfish/providers/<name>/` with a class that
   subclasses `wattfish.core.provider.VehicleProvider`:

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

2. Register it in `python/wattfish/providers/__init__.py` (`_PROVIDERS`).
3. Map library errors to `wattfish.core.errors` (`AuthError`,
   `VehicleUnreachableError`, `RequestRejectedError`, …).
4. Bundle its dependencies via `tools/vendor.sh`.

The login form is built from `settings_schema()`, and the UI shows only the
functions listed in `capabilities()`. Unimplemented commands raise
`NotSupportedError` by default. Backend, CLI and QML need no changes. If more
than one provider is registered, the login page shows a service selector.

## Building from source

```bash
git clone --recursive <repository-url> wattfish
cd wattfish
# (if cloned without --recursive)
git submodule update --init

mkdir -p build-aarch64 && cd build-aarch64
sfdk -c target=SailfishOS-5.1.0.11-aarch64 build ..
# RPM: build-aarch64/RPMS/wattfish-<version>-1.aarch64.rpm
```

For the emulator use the `i486` target (`build-i486`). The SDK's Qt Creator
can open `wattfish.pro` as well.

During the RPM build

- `tools/build_saic.py` copies the SAIC library from the submodule and applies
  the Python 3.11 backport,
- pycryptodome (C extension, used for AES) is compiled for the target from
  `third_party/pycryptodome-*.tar.gz`,
- translations are compiled, and all license texts are collected.

## Testing

**Unit tests (host)**

```bash
pip install pytest pycryptodome
cd python && python3 -m pytest tests
```

The tests cover the core, the security code, the backend event flow, the CLI
and the SAIC mapping with a mocked library – no network or car needed.

**Demo vehicle** – start the app or the CLI with `WATTFISH_DEMO=1` to get an
additional "Demo vehicle" service with a simulated car (any user name works,
password `wrong` simulates a failed login). `WATTFISH_DEMO_DELAY` sets the
simulated command delay in seconds.

**On the phone** – while [`wattfish-cli`](#command-line-wattfish-cli) is allowed in the settings:

```bash
wattfish-cli status            # cached values from the server
wattfish-cli status --fresh    # wakes up the car
```

App log output (the app only writes to the journal when it shows an error;
entries may appear under the booster's name, so filter for the text):

```bash
devel-su journalctl -b --no-pager | grep -iE "wattfish|sailfish-qml|python" | tail -50
```

## Screenshots for this README

The images in `docs/screenshots/` (`vehicle.png`, `tyres.png`, `climate.png`,
`position.png`, `settings.png`, `cover.png`) are taken on a phone: press *volume up* and
*volume down* at the same time; Sailfish OS saves the screenshot to
`~/Pictures/Screenshots/`. Copy it with e.g.

```bash
scp defaultuser@192.168.2.15:Pictures/Screenshots/<file>.png docs/screenshots/vehicle.png
```

Scale them down to about 540 px width before committing, and do not publish
personal data: cover the VIN on the settings page (blurred text can be
reconstructed) and mind that the position page shows where the car is. The
demo vehicle (`WATTFISH_DEMO=1`) is an alternative without real data.

## Translations and icon

- UI strings are English source texts (`qsTr`), German is provided in
  `translations/wattfish-de.ts`. The build updates the `.ts` files with
  `lupdate`; add German texts to `tools/translations_de.py` and run it.
- The launcher icon follows the
  [Sailfish OS app icon guidelines](https://sailfishos.org/design/icons/):
  base shape with one square corner, edge to edge, diagonal gradient and a
  flat metaphor inside the inset guide. It is rendered by
  `python3 tools/make_icons.py` (needs Pillow) in 86, 108, 128 and 172 px.

## Third-party library and Python 3.11

The SAIC client is included as git submodule in
`third_party/saic-python-client-ng`, pinned to a release tag and never
modified. Sailfish OS 5.x ships Python 3.11 while the library requires 3.12 –
but the only 3.12 feature it uses is the PEP 695 generic syntax in
`api/base.py`. `third_party/patches/py311_backport.py` rewrites that in the
build copy and verifies all files against the Python 3.11 grammar.

Update to a new release:

```bash
git -C third_party/saic-python-client-ng fetch --tags
git -C third_party/saic-python-client-ng checkout <tag>
git add third_party/saic-python-client-ng
```

Then compare the dependencies in `tools/vendor.sh` with the library's
`pyproject.toml`, run `./tools/vendor.sh` and the tests.

The other dependencies are pure-Python wheels unpacked into `python/vendor/`
by `tools/vendor.sh` (pinned versions, licenses kept).

## Roadmap

- **Timers for climate/heating** – the data model (`core/schedule.py`),
  storage and the headless runner (`wattfish-cli run-schedule`) exist; missing
  are the UI and the execution backends (vehicle-side timers where supported,
  otherwise a systemd user timer or Sailfish `timed` on the phone).
- Charging: schedule, charging port lock, target state of charge
- Find my car (horn/lights)
- Further brands via additional providers

## Licenses

Wattfish is free software under the [MIT license](LICENSE).

Bundled third-party code keeps its own license. All license texts are
installed with the app under
`/usr/share/wattfish/python/vendor/LICENSES/<package>/` and can be read in the
app under *Settings → Licenses*.

| Library | Version | Purpose | License |
|---|---|---|---|
| saic-python-client-ng | 0.16.0 | SAIC iSmart API client | MIT |
| httpx | 0.28.1 | HTTP client | BSD-3-Clause |
| httpcore | 1.0.9 | HTTP transport for httpx | BSD-3-Clause |
| h11 | 0.16.0 | HTTP/1.1 protocol | MIT |
| anyio | 4.16.0 | async I/O for httpx | MIT |
| idna | 3.20 | internationalised domain names | BSD-3-Clause |
| certifi | 2026.11.20 | Mozilla CA certificates | MPL-2.0 |
| typing_extensions | 4.16.0 | typing backports | PSF-2.0 |
| tenacity | 9.2.1 | retry logic | Apache-2.0 |
| dacite | 1.9.3 | dataclass conversion | MIT |
| pycryptodome | 3.24.1 | AES encryption | BSD-2-Clause / public domain |

`tools/vendor.sh` collects the license files of the wheels automatically
(`tools/collect_licenses.py`); those of pycryptodome and the SAIC library are
added during the RPM build.

Used from the system but not bundled: Python, PyOtherSide, Qt (incl.
QtLocation), Sailfish Silica and libsailfishapp.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
available under the Open Database License (also listed in the app under
*Settings → Licenses*).

## Author

Holger Kirn – [hkirn.github.io](https://hkirn.github.io)
