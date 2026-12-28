# AGENTS.md – guide for AI coding agents

This file is for AI agents (Claude Code, Codex, Copilot, …) working on
**Wattfish**. Read it completely before changing anything. The user-facing
documentation is `README.md`; this file adds the context, rules and decisions
an agent needs and that the code alone does not tell.

Keep this file up to date: when you change architecture, workflows or make a
decision worth remembering, add it here (see [Decision log](#decision-log)).

---

## 1. Working with the user (most important)

- **Language:** talk to the user in **German**. Code, comments, commit
  messages, README and this file are in **English**. UI source strings are
  English (`qsTr`), German translations live in `translations/`.
- **Two READMEs:** `README.md` (English) and `README.de.md` (German) have the
  same content. Change both together; the German one is a translation, not a
  summary.
- **Explain first when asked.** If the user asks for an explanation or a plan
  ("erst erklären", "geht das?"), explain feasibility and drawbacks and wait.
- **No build, commit or push without an explicit OK.** The user reviews code
  before it is built ("erst reviewen, bauen erst wenn ich es will"). Typical
  flow: implement → run host tests → show the diff / summarise → user reviews
  → user says *bauen* → build → user tests on the phone → user says
  *committen* / *pushen*.
- **The user tests on the real phone and car** (Jolla Phone, Sailfish
  OS 5.2 aarch64; the SDK targets are 5.1;
  MG4 Electric). Never claim something works on the car unless the user
  confirmed it. Say clearly what was only tested on the host or emulator.
- **Never publish personal data.** The GitHub repo is public. Screenshots or
  logs from the user's car may contain the VIN or GPS position – pixelate /
  remove before committing. Never commit `config.json`/`security.json`.
- **Installations need a confirmation on the device.** `sfdk deploy --sdk`
  (emulator) shows "Please confirm installation on device"; without the
  confirmation the install times out ("Deploy failed"). Whenever you start an
  installation, tell the user right away to confirm it on the device.
- **Passwords:** never type the user's passwords anywhere. The deploy script
  lets the user enter them interactively.

## 2. Project overview

Wattfish is an unofficial Sailfish OS app to remote control connected cars.
First backend: **SAIC iSmart** (MG, Maxus) via the Python library
[saic-python-client-ng](https://github.com/SAIC-iSmart-API/saic-python-client-ng).

- UI: QML + Sailfish Silica (`qml/`), launched by `sailfish-qml` (no C++).
- Logic: Python 3.11 (`python/wattfish/`), connected via PyOtherSide.
- Packaging: RPM built with the Sailfish SDK (`sfdk`), qmake project
  `wattfish.pro`, spec `rpm/wattfish.spec`.
- Repository: https://github.com/hkirn/Wattfish-MG (public, branch `master`),
  project website https://hkirn.github.io.
- The local checkout folder is still called `MG4App` (historic name, see
  decision log); the app/package is `wattfish`.

## 3. Architecture and rules

```
QML (qml/)  ──PyOtherSide──▶  wattfish.backend ──▶ wattfish.core (brand-neutral)
wattfish-cli ───────────────▶  (same core)          └─▶ wattfish.providers.saic → saic_ismart_client_ng
                                                    └─▶ wattfish.providers.fake (demo vehicle)
```

**Hard rules**

1. **Only `python/wattfish/providers/saic/` may import `saic_ismart_client_ng`.**
   `tests/test_core.py::test_saic_library_only_imported_by_saic_provider`
   enforces it. QML and backend only know `wattfish.core`.
2. **Every vehicle action is a command object** (`core/commands.py`). UI, CLI
   and future timers execute the same objects. Commands that open the vehicle
   set `security_relevant = True` (unlock, tailgate): they need the security
   code if set and are **never allowed in timers** (`Schedule.__post_init__`).
3. **The security code is checked in the Python backend**, not only in QML,
   so every front end follows the same rule (`wattfish/security.py`).
4. **QML never blocks:** backend work runs on its own asyncio loop in a thread
   (`Backend._submit`), results come back as PyOtherSide events.
5. **Errors are brand-neutral** (`core/errors.py`); providers map library
   exceptions to them; QML translates the `code` into text (`errorText()` in
   `qml/wattfish.qml`).
6. **Features drive the UI:** providers report `capabilities()` (set of
   `Feature`) and `climate_limits()`; QML hides what is not offered
   (`app.has("…")`).
7. **Every function is documented in the code**, incl. its input data (user's
   rule). Python: docstring with `Args:` (every parameter: meaning, unit,
   allowed values), `Returns:` and `Raises:` where they apply; dataclasses
   list their fields under `Attributes:`. QML/JS: `/** … @param {type} name …
   @returns … */` directly above the function. In tests a description is
   enough. `tests/test_docs.py` enforces it.

**Backend → QML events** (`wattfish/backend.py`)

| Event | Payload |
|---|---|
| `busy` | `(running, operation)` – counted in QML (`busyCount`) |
| `loggedIn` | list of vehicles |
| `loggedOut` | `removed` – false = password still in the protected storage |
| `vehicle` | `{id, name, model, brand, features[], limits{}}` (`limits` = climate limits) – sent again when features change |
| `status` | `(VehicleStatus dict, fresh)` |
| `commandDone` | command type |
| `error` | `(code, operation, detail)` |

QML calls the module functions at the bottom of `backend.py` (`startup`,
`login`, `resume` (app start), `release_password`, `sync` (app back in the foreground), `select_vehicle`, `refresh`, `run_command(cmd, pin)`,
`logout`, `licenses`, `security_status`, `set_pin`, `clear_pin`, `set_show_map`, `set_cli_allowed`,
`shutdown`).

**Status handling (backend)**

- `get_status(fresh=False)` = server's cached status (cheap, does not wake the
  car, but **incomplete**: no interior temperature/odometer/charging data);
  `fresh=True` wakes the car (up to ~30 s).
- The backend keeps the last status (`Backend._status`) and **merges** new
  responses into it (`VehicleStatus.merged_with`), so partial responses do not
  clear known values. Fields that must disappear (e.g. charging power after
  charging ended) are set to an explicit value (`0.0`), not `None`.
- Provider command methods return the status from the command's reply
  (`VehicleStatus | None`; SAIC: `basicVehicleStatus` of `VehicleControlResp`).
  If the command succeeded and `confirmed_by(reply_status)` is True, the
  backend takes it over (`_apply_status`, `commandDone` first, then `status`)
  and does **not** read the status again. Otherwise (no/unclear reply status,
  or a failed command) it waits `post_command_delay` (2 s) and reads the live
  status (`_refresh_after_command`); if that fails it
  silently falls back to the cached status if that is newer. The cached status
  never confirms a failed command (it may be older than the command). For a sent command that reported
  an error, the error is only shown if `Command.confirmed_by(status)` (status
  read **after** the command) does not return True; otherwise it counts as
  success (`commandDone`). Seen on the real car: `stop_ac` → return code 500,
  but the climate was off. **Note:** 500 is *not* from the SAIC server – it is
  the library's own `UNEXPECTED_FAILURE` for any unexpected exception during
  the request (network, JSON, decryption, dacite conversion …); the real
  cause is the exception's `__cause__`, which `apilog.error` writes as a
  "caused by" chain with source location. Commands without an observable state (tailgate)
  return None → the error is shown. Commands that were **not sent**
  (security code wrong/locked, `NotSupportedError`, `AuthError`, not
  configured) do not trigger a status read.
- Commands with `needs_confirmation` (charging) are handled by
  `_confirm`: the reply is not used, the live status is read up to twice after
  `settle_seconds`; if it still shows the old state the error `not_confirmed` is
  reported. Reason: nothing tells which car supports it. The CLI does not check.
- Operations are serialised (`_operation_lock`, in the order they were started),
  so commands do not overlap. A command started while a status read runs waits
  for it. `logout` aborts everything else (`cancel_others`).
- `_refresh` sends the `vehicle` event first if that is still missing (`_meta` is
  None, e.g. app started offline); without features QML shows no buttons.
- `sync()` runs when the app returns to the foreground
  (`onApplicationActiveChanged`): it reads the **cached** status only, silently
  (no `busy`, no `error`), not within `sync_min_interval` (60 s) of the last
  read and not while an operation runs. The result is applied only if its
  data time is newer than the known status (the cache may lag behind a
  command). If it is more than `live_values_max_age` (10 min, user's choice) newer than the
  last live status, all known values except the odometer and the position are
  dropped first, because the cache lacks e.g. charging data and interior
  temperature. The position has its own time (`position_timestamp`).
- The cached SAIC status **may lack the position** (`gpsPosition` with null
  values, seen in the API log) or contain one **without time and GPS quality**
  (seen on the user's car, correct while parked; the user assumes that it is
  saved when the car is parked, not verified). Live reads have all values.
  `POSITION_FIELDS` are always merged together, so that an old time never
  appears at a new position. The position is not stored on disk.
- `_update_vehicle_meta()` re-sends the `vehicle` event when a status changed
  the provider's capabilities (e.g. seat heating detected).

**SAIC provider specifics** (`providers/saic/provider.py`)

- Region → `SaicApiConfiguration.mg_eu/mg_au/mg_tr/mg_br/maxus_eu`.
- Re-login once on `SaicLogoutException` inside `_call`.
- Only one login per account: Wattfish and the official app log each other out
  (confirmed by the user, for whom Wattfish replaces the official app). A
  secondary account is documented as a workaround, untested with Wattfish.
- Login errors: the library wraps technical failures with `raise … from`, so an
  error **with** `__cause__` is not about the credentials. Only a refusal without
  a cause becomes `AuthError` (→ login page); `httpx.NetworkError` and
  `ConnectTimeout` become `NoConnectionError` (`no_connection`). The code SAIC
  sends for a wrong password has not been seen in a log yet.
- Temperature: `temperature_to_idx(series, °C)`; MG4 = series `EH32`,
  17–31 °C, idx = °C − 14 (**verified on the real car**: 21 °C → 21 °C).
- Value conversions follow `saic-python-mqtt-gateway` (mileage /10, range /10,
  SoC from `bmsPackSOCDsp`/10 or `extendedData1`, invalid temperature 87).
- Seat heating: the model configuration `HeatedSeat` (1 levels, 2 on/off,
  0 none) is **unreliable** – the user's MG4 has seat heating but the UI hid
  it. Seat heating is offered if the config is not `"0"` (missing/empty =
  unknown → offered) **or** the status reported seat levels (`_seats_seen`).
  Rear seats only if the status reported rear levels (the MG4 has none).
  **Confirmed by the API log of the user's MG4:** `HeatedSeat: "0"` and
  `SWH: "0"` (steering wheel heating) although both are fitted – never hide
  features based on the model configuration alone. The cached status has the
  seat levels as `null`, so seat heating appears after the first live read.
- API log: the provider's library object is wrapped in `_LoggedApi`, which
  logs every coroutine call, its result (dataclasses → dict) or exception via
  `wattfish.apilog`; redaction by field names and VIN/e-mail patterns. A new
  provider should wrap its library the same way.
- Vehicle on: return code 8 with reason "(1)" / "Vehicle is powered on" →
  `VehicleOnError` (`vehicle_on`); seen for lock and climate while the status
  had `powerMode 2` (key seen). `powerMode` → `VehicleStatus.powered_on`
  (0 off, >0 on; only 0 and 2 observed). QML warns with a remorse timer before
  sending a command while `powered_on` is true (warn, never block).
  The car cannot be switched off remotely (no documented API; issue #2 asks
  whether the official app can lock in this state). A rejection takes ~30 s:
  the library polls the command result with the event id every
  `sms_delivery_delay` (3 s) and treats **every** non-zero return code during
  polling as "retry" (`SaicApiRetryException`) until `stop_after_delay(30)`,
  so even a final code 8 is repeated until the time limit. Not patched here
  (submodule stays unmodified); an upstream change would be the right place.
- Rate limit: return code 8 with reason "(71)" / "Too frequent operations"
  → `RateLimitedError` (`rate_limited`). Seen on the MG4 after three remote
  climate starts within ~30 min (12 V battery at 12.3 V). Cleared by starting
  the car once with the key, switching off and locking. Other rejections
  (code 8) stay `RequestRejectedError`; QML appends the server's message.
- `stop_ac`: the SAIC backend answers with an HTML **502 Bad Gateway**
  (library: `JSONDecodeError` → return code 502, earlier seen as "failed
  unexpectedly" 500) although the car switches the climate off. Server-side,
  handled by `confirmed_by`; issue #1 closed.
- Read timeout: `READ_TIMEOUT = 15.0` passed to `SaicApiConfiguration`
  (library default 5 s caused `ReadTimeout` on the charging data right after
  waking the car).
- Charging power: `ChrgMgmtData.decoded_power` (current × voltage, negative
  while charging) → `abs`, rounded, `0.0` when not charging, ≥ 400 kW dropped.
  **Verified on the real car:** 4.6 kW shown while the AC charger showed
  4.9 kW – battery side vs. AC side, ~94 % on-board charger efficiency.
  Also plausible for DC fast charging (`ccuOffBdChrgrPlugOn 1`,
  `chargingType 7`): ~29 kW at a shared 60 kW charger, confirmed by the user.
- AC input (not shown yet): `onBdChrgrAltrCrntInptCrnt` / 5 = A,
  `onBdChrgrAltrCrntInptVol` x 2 = V (same as the MQTT gateway). At a 32 A
  single-phase charger (log 2026-12-25): 30.6 A x 226 V = 6.9 kW, while the
  battery got 3.6-5.4 kW with the car on and 6.3 kW (92 %) with it off; the car
  itself uses the difference (what for is not in the log). The number of phases
  is not reported, so the AC power cannot be calculated for every charger.
- Remaining charging time: `chrgngRmnngTime` in minutes, invalid (1023) if
  `chrgngRmnngTimeV` is 1. **Verified on the real car** at a DC charger: charging
  values (32.5 kW, 1 h 17 min left) matched the infotainment. Current limit: `bmsAltngChrgCrntDspCmd` 1-4 = 6/8/16 A/
  max (→ 0 A = no limit), **display only**: set in the car it is reported
  correctly (verified on the real car), set remotely the MG4 ignores it (issue #3).
- In the first minute of DC charging the car reports `bmsChrgSts` 5 (plugged in,
  not charging yet), then 10 with an invalid remaining time, so the time appears
  a little later. This is no error.
- Tyre pressure: raw value x 0.04 = bar (factor of the MQTT gateway; 1-254 valid),
  also part of the cached status. Raw 66-72 on the user's MG4 = 2.64-2.88 bar;
  **verified on the real car**: the values match the car's display. No warning: the target
  pressure is not reported and `wheelTyreMonitorStatus` (0 on the MG4) is not
  understood.
- Invalid sensor values arrive as −128 (SoC, range, interior temperature,
  mileage) and are already dropped by the conversion helpers.

## 4. Repository layout

| Path | Content |
|---|---|
| `qml/wattfish.qml` | ApplicationWindow, shared state, Python bridge, event handlers |
| `qml/pages/` | `VehiclePage` (main, climate page attached for swipe), `ClimatePage` (position page attached), `ChargingPage` (start/stop, current limit set in the car; opened by menu or a tap on the battery card), `PositionPage`, `MapPage` (full-screen map), `VehicleMap` (QtLocation map, only via `Loader`), `SettingsPage`, `LoginPage` (form from provider schema), `VehicleSelectPage`, `PinDialog` (keypad), `CliWarningDialog` (before the password is stored weakly encrypted), `ErrorBanner` (persistent multi-line error box, `app.errorMessage`), `Card` (rounded surface that groups content, optionally tappable) and `ValueTile` (label + value), `BatteryBar` (also on the cover), `TyreDiagram` (car from above with tyre pressures), `HeaterComboBox` (selection list in a card, warm colour while on, returns to `reportedIndex` after every operation; base of `OnOffComboBox`), `OnOffComboBox` (off/on selection for heaters, same look as the seat heating levels), `LicensesPage`, `LicenseTextPage`, `StartupPage`, `Format.js` |
| `qml/cover/CoverPage.qml` | cover (SoC, range, charging/lock state, refresh action) |
| `python/wattfish/core/` | `models.py`, `provider.py` (interface), `errors.py`, `commands.py`, `schedule.py` |
| `python/wattfish/providers/` | registry `__init__.py`, `saic/`, `fake/` |
| `python/wattfish/backend.py` | QML bridge |
| `python/wattfish/cli.py` | `wattfish-cli` (login, status, exec, pin, schedules, run-schedule) |
| `python/wattfish/security.py` | security code store (PBKDF2, lockout) |
| `python/wattfish/apilog.py` | optional API log: rotating file, redaction of personal data |
| `python/wattfish/licenses.py` | license list for the app |
| `python/wattfish/config.py` | config store (no passwords) |
| `python/wattfish/obscure.py` | weak encryption of `cli-login.json` (key in the code) |
| `python/wattfish/secretstore.py` | password in Sailfish Secrets (ctypes) |
| `python/wattfish/storage.py` | reading/writing the JSON files (atomic, 0600, synced), damaged files |
| `python/vendor/` | pure-Python dependencies + `LICENSES/` (generated by `tools/vendor.sh`, committed) |
| `python/tests/` | pytest suite (host) |
| `third_party/saic-python-client-ng/` | git submodule, pinned tag, **never modified** |
| `third_party/patches/py311_backport.py` | rewrites PEP 695 generics for Python 3.11 |
| `third_party/pycryptodome-*.tar.gz` | sdist, compiled in the RPM build |
| `tools/` | `vendor.sh`, `build_saic.py`, `collect_licenses.py`, `make_icons.py`, `translations_de.py`, `make_guide_pdf.sh` |
| `rpm/wattfish.spec`, `rpm/wattfish.changes` | packaging, changelog (add an entry per version) |
| `deploy.sh` | install an RPM on the phone |
| `README.md`, `README.de.md` | user documentation, English and German (keep in sync) |
| `docs/Kurzanleitung.md` | German quick guide, attached to every release as PDF (`tools/make_guide_pdf.sh`) |
| `.github/ISSUE_TEMPLATE/` | bilingual GitHub bug report form; keep its region list in sync with the login form of the SAIC provider |
| `docs/screenshots/`, `docs/social-preview.png` | README images |
| `bin/wattfish-cli` | shell wrapper installed to `/usr/bin` |

Generated / ignored: `build-*/`, `dist/`, `python/.generated/`, `*.qm`.

## 5. Commands

```bash
# host tests (needs pytest + pycryptodome; conftest generates python/.generated)
cd python && python3 -m pytest -q tests
#   without system packages (python/.testdeps is git-ignored and survives):
#   pip install --target python/.testdeps pytest pycryptodome==3.24.1
#   cd python && PYTHONPATH=.testdeps python3 -m pytest -q tests

# RPM build (only when the user asked for it!)
cd build-aarch64 && ~/SailfishOS/bin/sfdk -c target=SailfishOS-5.1.0.11-aarch64 build ..
#   other targets: SailfishOS-5.1.0.11-armv7hl, SailfishOS-5.1.0.11-i486 (emulator)

# update translations (lupdate runs inside the SDK target)
~/SailfishOS/bin/sfdk tools exec SailfishOS-5.1.0.11-i486 -- \
    sh -c "cd $PWD && lupdate -no-obsolete qml -ts translations/wattfish-de.ts translations/wattfish.ts"
python3 tools/translations_de.py      # fill German texts; add new strings to its DE dict first

# re-vendor dependencies (versions pinned in tools/vendor.sh)
./tools/vendor.sh

# icon
python3 tools/make_icons.py           # needs Pillow

# install on the phone (the user runs it; asks IP, password twice)
./deploy.sh [path/to/rpm]

# emulator deploy (i486 build)
cd build-i486 && ~/SailfishOS/bin/sfdk -c target=SailfishOS-5.1.0.11-i486 \
    -c device="Sailfish OS Emulator 5.1.0.11" deploy --sdk
```

Python 3.11 compatibility of app code: keep it parseable with
`ast.parse(src, feature_version=(3, 11))` (no PEP 695 generics, no 3.12 stdlib).

## 6. Pitfalls and environment facts

- **Python 3.11 on the device**, the SAIC library needs 3.12 → the submodule
  is copied and patched at build time (`tools/build_saic.py`), never edited.
- **RPM version comes from git** once the repo has tags: `sfdk` names untagged
  builds e.g. `wattfish-0.3.1+master.<date>.<hash>-1`. For a release, bump
  `Version:` in the spec **and** `__version__` in `python/wattfish/__init__.py`,
  add a changelog entry, tag `vX.Y.Z` on that commit, then build.
- **SailfishOS:Chum** (not submitted yet): OBS builds from a tarball of the tag
  incl. submodule (without `rpm/`), so the spec must not use
  `%{_sourcedir}/..` directly but `$SRC` (set in `%build` and `%install`). The
  store data is the last paragraph of `%description`, only with `%_chum`, valid
  YAML without empty lines. `AIRating: V` was agreed with the user.
  Declare every build tool in `BuildRequires`: `sfdk` supplies e.g. `make`
  itself, so a missing entry does not show up in our own build.
- **Sailjail:** the app runs sandboxed (`wattfish.desktop`,
  `OrganizationName=org.wattfish`, `Permissions=Internet;Secrets`). Config dir
  `~/.config/org.wattfish/wattfish/` (`config.json` without password, `cli-login.json` only while the CLI is allowed, `security.json`,
  `schedules.json`, `preferences.json`, all 0600); data dir
  `~/.local/share/org.wattfish/wattfish/` (API log). The sandboxed app cannot
  write elsewhere in the home directory (no `Documents` permission on purpose).
  **Files the app reads must be in its own folder** (`/usr/share/wattfish`). Of
  the rest of `/usr/share` it only sees what the Sailjail permissions list (e.g.
  `icons`, `themes`), not `licenses`; hence the second copy of `LICENSE` in the
  spec. Tests on the host and `wattfish-cli` run without the sandbox and do not
  show such errors.
- **Sailfish Secrets** (`secretstore.py`): the QML module cannot read secrets (no
  identifier), hence Jolla's C library via ctypes. `create_collection` without
  authentication plugin = device lock, with one = separate passphrase. No
  overwriting (delete + store). The service identifies an app by its **complete
  command line**; another app or other parameters get error 10. After each
  restart the device lock is asked once, over SSH that is refused (error 11).
  Reading is silent by default (`ask=False`: error 60 if locked →
  `password_release`, the UI explains it); only `release_password()` triggers the
  system's question. Its text is fixed, only `COLLECTION`/`NAME` can be chosen;
  changing them forces all users to log in again.
  Not installed by default in the emulator. **Confirmed on the user's phone:**
  update with new login, app restart, hint and release after a phone restart,
  refused release with retry, logout; with a test app also package update and a
  second app being refused. The
  emulator's service crashed when the app was killed while it waited for the
  device lock (systemd restarts it).
- **Logs:** the app writes to the journal only when it shows an error (QML
  `console.warn`); started from the app grid the entries may carry the
  booster's name, so filter for the text:
  `devel-su journalctl -b --no-pager | grep -iE "wattfish|sailfish-qml|python"`.
  Python logging is not configured in the app (only WARNING+ reaches the
  journal). For library traffic use the **API log** (`wattfish/apilog.py`):
  off by default, toggled in Settings or `wattfish-cli log on`, written to the
  data dir, logger `wattfish.api` (does not propagate).
- **devel-su** reads its password from the terminal. Automating it (pty
  helper, `SSH_ASKPASS`) did **not** work on the user's phone – `deploy.sh`
  therefore lets the user type the password (SSH once via ControlMaster,
  devel-su once).
- **Emulator:** SSH `-p 2223` with `~/SailfishOS/vmshare/ssh/private_keys/sdk`
  (`defaultuser` or `root`); no `devel-su`, no `mcetool`. Apps started via SSH
  get no visible window while the lock screen is active, the lock screen
  cannot be dismissed remotely, lipstick screenshots are white and the
  VirtualBox screenshot crops the 720×1600 display → **screenshots come from
  the user's phone** (volume up + down). Restore any setting you change in the
  emulator (e.g. MCE `inhibit_blank_mode` back to 0).
- **Silica specifics** (Qt 5.6 / QtQuick 2.6): no `topPadding` on `Text`, no
  `String.repeat`; verified available: `Notice`, `ButtonLayout`, `Remorse`,
  `Keypad`, `Format`/`Formatter`, `Icon`, `HighlightImage`;
  theme icon `image://theme/icon-m-backspace` exists.
  `DialogHeader` logs `pageStack._pageStackIndicator` warnings when the app is
  started via SSH (environment issue, not ours).
- **Map:** QtLocation 5.4 fork with the system plugin `osm`; its only
  parameter is `useragent` (must name the app, OSM tile usage policy; contains the
  project URL as contact, keep it stable; must be
  a **literal string**: a binding is still empty when the plugin reads it, and
  the server answers an empty User-Agent with "Access blocked" tiles), tile
  host and cache directory are fixed. The map is only created while the
  position page is open and `app.showMap` is set (privacy, explained in the
  settings); attached pages are created early, hence `PositionPage.opened`.
  Its space is reserved beforehand (`mapArea`), so the page does not jump;
  round corners via `OpacityMask` (the wallpaper shines through the page).
  The attribution must stay visible; no prefetching or offline tiles.
  Starts at zoom 18 (user's choice), the maximum of the plugin.
  **Confirmed on the user's phone:** map, position, map switch and handing over the
  position with a `geo:` URL to an installed map app (HERE).
- **Checking QML on the host:** there is no `qmllint`, but all pages can be
  loaded with the SDK target's Qt (`QT_QPA_PLATFORM=minimal`,
  `QT_LOGGING_TO_CONSOLE=1`, `QQmlApplicationEngine` via Python `ctypes` in the
  i486 target, stub `app`/`py`/`notice`). This finds syntax and type errors,
  not layout or map problems.
- **Licenses:** every bundled package needs its license in
  `python/vendor/LICENSES/<name>/` (`info.json` + texts). `vendor.sh`,
  `build_saic.py` and the spec handle it; a test checks all are present.
- **Icon** must follow the Sailfish app icon guidelines (base shape with one
  square corner, edge to edge, no shadow, flat metaphor in the inset guide).

## 7. Release checklist

1. User approved code and tested the build on the phone.
2. Version bumped (spec + `__init__.py`), changelog entry, tests green.
3. **German quick guide (always, user's rule):** update
   `docs/Kurzanleitung.md` to the release (version in the subtitle, new or
   changed functions, install command with the new file name).
4. Commit, tag `vX.Y.Z`, push `master` and tag (only with the user's OK).
5. Build aarch64, armv7hl, i486 from the tagged commit; `sha256sum` →
   `dist/SHA256SUMS`; release notes in `dist/RELEASE_NOTES.md` (English) with
   a German section *Kurzanleitung* linking the guide;
   `tools/make_guide_pdf.sh` → `dist/Wattfish-Kurzanleitung.pdf`.
6. `gh release create vX.Y.Z -R hkirn/Wattfish-MG --verify-tag …` with the
   RPMs, `SHA256SUMS` and `Wattfish-Kurzanleitung.pdf`.

## 8. Decision log

Chronological; add new entries at the end.

| # | Decision | Reason |
|---|---|---|
| 1 | QML/Silica UI + Python backend via PyOtherSide, no C++ | reuse the Python SAIC library; launched by `sailfish-qml` |
| 2 | Distribution via own RPMs / OpenRepos-style, not Harbour | allows bundling Python libs incl. a C extension (pycryptodome) |
| 3 | Brand-neutral provider abstraction, SAIC library only in its provider | later switch library or support other brands |
| 4 | Credentials stored in plain JSON (0600) in the Sailjail config dir | user's choice over Sailfish Secrets (simplicity) |
| 5 | Commands as serialisable objects, schedule model + headless CLI from the start | prepare climate/heating timers that run while the app is closed |
| 6 | Python 3.11 backport by rewriting PEP 695 syntax at build time | device has 3.11, library only uses that 3.12 feature |
| 7 | SAIC client as git submodule (pinned tag, 0.17.0 since 2026-12-28), dependencies vendored | clear provenance and easy updates; submodule stays unmodified |
| 8 | Optional security code (4–8 digits) for unlock and tailgate, PBKDF2 hash, lockout 30 s doubling to 15 min after 3 failures, checked in the backend | user wanted protection of commands that open the car; not for logout/settings (user's choice) |
| 9 | Launcher icon redrawn after the Sailfish icon guidelines | first round icon did not meet the guidelines |
| 10 | `deploy.sh` with interactive passwords (SSH once, devel-su once) | automatic password handling failed on the device |
| 11 | Renamed MG4App → **Wattfish** (`Obsoletes: mg4app`, `wattfish-cli migrate`) | avoid the MG trademark in the name, name fits other brands |
| 12 | Ship all license texts, own MIT license, Licenses page in the app | license obligations of bundled libraries |
| 13 | README in English and detailed; screenshots from the user's phone, VIN pixelated | public GitHub repo |
| 14 | Published to GitHub `hkirn/Wattfish-MG`, release v0.3.1 with aarch64/armv7hl/i486 RPMs | user request |
| 15 | Read the live status after every sent command (also failed ones), merge partial status | status stayed "climate off" after a successful command; a failed reply may still have been executed by the car; cached status cleared known values |
| 16 | Seat heating detected from the status as well as the model configuration | MG4 config did not report seat heating although the car has it |
| 17 | Charging power shown while charging (vehicle page + cover) | user request; snapshot value, no polling to protect the 12 V battery |
| 18 | Climate page attached to the vehicle page (swipe left), menu entry kept | user request; standard Sailfish pattern |
| 19 | All heaters use combo boxes (seats: levels; steering wheel, rear window, rear seats: off/on) | uniform look requested by the user; commands stay |
| 20 | German README (`README.de.md`) next to the English one, same content | user request |
| 21 | Optional API log of the library communication in the app's private data dir, redacted, off by default, setting in `preferences.json` | troubleshooting (e.g. unlock without reaction); user chose the private folder over `~/Documents` |
| 22 | A sent command with an error counts as successful if the status read afterwards shows the requested state (`Command.confirmed_by`) | API log showed `stop_ac` failing with 500 while the car switched off; avoid misleading error messages |
| 23 | Every release includes a German quick guide (`docs/Kurzanleitung.md`, PDF asset, German section in the release notes) | user's rule for all future releases |
| 24 | API log writes the cause chain of failed library calls | the library's 500 hides the real error (research: no public reports on `stop_ac`); needed to analyse or report it upstream |
| 25 | Own error `rate_limited` for SAIC's "too frequent operations" (71) with instructions; other rejections show the server's reason | the generic "rejected" message did not tell the user how to unblock the car |
| 26 | Errors of commands/refreshes go to `ErrorBanner` on the page, not to a `Notice` (Notices only for short confirmations) | Silica Notices are one line and vanish before longer texts (e.g. the rate-limit hint) are readable |
| 27 | Status from the command reply is taken over when it confirms the command; status read only if unclear or failed | user's observation: the reply already contains the full status; saves ~10-15 s and API calls |
| 28 | `vehicle_on` error, *Power state* row and a cancellable warning before commands while the car is on (warn, not block) | the car refuses lock/climate while switched on; `powerMode` semantics only partly known |
| 29 | SAIC read timeout 15 s; `stop_ac` 502 documented as server-side (issue #1 closed) | API log with cause chain showed HTTP 502 from SAIC's gateway and a 5 s read timeout |
| 30 | Cached status read when the app returns to the foreground, newer data only, never a live read | user saw newer data only after restarting the app; a live read each time would wake the car and drain the 12 V battery |
| 31 | All functions documented incl. input data, checked by a test | user's rule |
| 32 | Position page right of the climate page: fixed map preview with zoom buttons, full-screen map on tap (swipe back off there) | user's choice; a movable map collides with swiping back |
| 33 | Map can be switched off, on by default, privacy explained in the settings; no own location, no address lookup | user's choice; the tile server learns the IP address and the rough position |
| 34 | `wattfish-cli migrate` removed without replacement (`Obsoletes: mg4app` stays) | user's decision; MG4App (<= 0.2.0) data no longer needs to be taken over |
| 35 | Vehicle page in the style of the map: `Card` surfaces, lock/unlock side by side, one line for doors/windows/tailgate/bonnet ("Everything closed" only if all were reported), tiles without unknown values | user's choice from a draft; confirmed on the phone |
| 36 | Same card style on the climate, settings and position pages, battery bar on the cover; climate page with large temperature and an accent on the likely action (start while off, stop while on) | user's choice from the draft; forms, lists and license pages keep the plain Silica look |
| 37 | README shows the position page with the real map, coordinates covered | approved by the user at first; since 2026-12-26 the map is hidden as well, because it showed where the car is parked. Ask before publishing any location data |
| 38 | A damaged `security.json` blocks unlock/tailgate (`pin_damaged`) and is only removed by a successful login | fail closed: before, an empty file silently disabled the code; the account password proves ownership |
| 39 | Operations run one after the other; only live data confirms a failed command | a cached "locked" could hide a failed lock command; overlapping replies could show an older state |
| 40 | Linking a car to the account stays in the manufacturer's app; explained in the docs and by a lasting hint on the login page (`no_vehicle`, set in QML when `loggedIn` has no vehicles) | the SAIC library has no function for it; needed once per car only |
| 41 | Password only in Sailfish Secrets (replaces 4); `config.json` has `version` 2, older files are deleted at start without migration and the user logs in again; never a silent fallback to plain text | user's decision |
| 42 | `wattfish-cli` cannot log in for now (`password_locked`) | user postponed it; storing in a file again only as an opt-in with a warning, together with timers |
| 43 | Own hint with a *Release* button before the system's question; names `Wattfish`/`Password` | user found the system's text unclear; it cannot be changed |
| 44 | Replaces 42: *Settings → Command line* allows `wattfish-cli` after a warning page; the password is then also in `cli-login.json` (0600, encrypted with a key from the code, `obscure.py`: obfuscation only, never call it secure), deleted when switched off or logged out; `wattfish-cli login` refuses providers with a required password | user's decision; the app itself keeps using Secrets; switch and CLI confirmed on the phone |
| 45 | Publish via SailfishOS:Chum first, OpenRepos when it is reachable; Harbour postponed | Chum only needed a spec change; Harbour needs the `harbour-` name, no `/usr/bin/wattfish-cli`, no Connman, and `.so` files only in `lib/` (replace pycryptodome by the system's OpenSSL); acceptance uncertain |
| 46 | Charging page with start/stop, no security code; success only after the status confirms it | user's choice; first feature after publishing in the forum, chosen because the user can test it on the own car; the target group is very small |
| 47 | AC current limit only shown, for all cars; setting it was removed before the release, findings and request kept in GitHub issue #3 | user's decision; the only test car ignores it and nothing tells which car accepts it |
| 48 | Tyre pressure as a car seen from above on the vehicle page, no warning | user's choice from two drafts (the other one: four tiles); no target pressure is reported |

## 9. Open items / ideas

- Timers for climate/heating: UI and execution backends (vehicle-side if
  `Feature.CLIMATE_SCHEDULE`, else systemd user timer / `timed` calling
  `wattfish-cli run-schedule <id>`).
- Charging, tested by the user on the car (API logs 2026-12-23, 2026-12-25
  and 2026-12-26):
  - **Confirmed:** remaining time; stopping at a DC charger; stopping and
    starting again at an AC charger without replugging. Accepted replies have
    `chrgCtrlResp` 1 and `rvcReqSts` 2. This works with the vehicle on
    (`powerMode` 2) and a door open, unlike lock and climate. Five charging
    commands within 3 min did not trigger the rate limit (71).
  - Stopping also works with the car off and locked (log 2026-12-26).
  - **AC current limit:** cannot be set remotely on the user's MG4 (error-free
    reply, but `bmsAltngChrgCrntResp` 0 and `rvcReqSts` 3). All tests, logs, the
    request, reports about other cars and the open questions are in
    [issue #3](https://github.com/hkirn/Wattfish-MG/issues/3); add new findings
    there. Works on the MGS6 according to mg-saic-ha.
- More charging functions (all in the library): charging schedule (runs in the
  car, no background service needed), cable unlock (security code suggested),
  then battery heating and target SoC (depend most on the model).
  Target SoC only if the model configuration has `BType` = 1 (NMC battery, rule
  of the MQTT gateway). The user's MG4 has `BType` 2 and no charge limit in its
  menu (confirmed by the user), yet the API reports 90 %
  (`bmsOnBdChrgTrgtSOCDspCmd` 6): a reported value does **not** prove support.
- Find my car (horn/lights).
- Cover action for locking was planned but not added (no suitable cover icon).
- Interior temperature/odometer are missing right after app start until a
  live refresh (the cached status does not contain them).
- Ideas from [Cabin Comfort for MG](https://github.com/AcePalsgaard/cabin-comfort-mg)
  (MIT, name it if code is reused; read in the code only, not verified on our car):
  - Faster rejection: it treats return code 8 as final (except reason 253)
    instead of polling for 30 s. Check whether this works in the SAIC provider
    without changing the submodule.
  - Own hints for two more code 8 reasons: "(40)" = climate refused while
    plugged in but not charging (it starts a charge and restores the settings
    afterwards; a hint is enough for us at first); "(253)" = the car has just
    woken up, the same command works a minute later.
  - Climate for up to ~40 min: restart the ~10 min run up to 4 times, check
    the live status in between whether the car is in use (needs a background
    service, see timers).
- Keep the last known values with their time across app starts (without the
  position), so the page is filled right after the start.
- Session token instead of logging in at every app start (each login logs out
  the official app). Plan agreed with the user, after the charging functions:
  1. Store the token in Sailfish Secrets in addition to the password and reuse
     it until it expires (`expires_in` = 180 days in the API log) or the server
     ends the session (e.g. login by another app); then log in again.
  2. Setting "Store password", on by default. Off = only the token is kept and
     the user enters the password again when it is no longer valid.

  The token opens the car as well, so it needs the same protection. To solve:
  the library has no public way to set a token (`user_token` and the expiry are
  private fields of `AbstractSaicApi`; suggest an extension upstream), it does
  not use the `refresh_token` of the login reply (unknown whether that works),
  and `wattfish-cli` has to share the token, as its own login would probably end
  the session of the app.
