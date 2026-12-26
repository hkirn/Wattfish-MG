import asyncio
import json
import queue
from dataclasses import replace

import pytest

from wattfish import cli
from wattfish.backend import Backend
from wattfish.config import AppConfig, ConfigStore
from wattfish.core.commands import ClimateCommand
from wattfish.core.schedule import Schedule, ScheduleStore


class Events:
    def __init__(self):
        """Start with an empty event queue."""
        self.q = queue.Queue()

    def __call__(self, event, *args):
        """Record an event; used as ``sender`` of the backend.

        Args:
            event: Event name.
            args: Payload of the event.
        """
        self.q.put((event, args))

    def wait_for(self, name, timeout=5):
        """Skip events until ``name`` arrives; an error event fails the test.

        Args:
            name: Name of the expected event.
            timeout: Seconds to wait for each event.

        Returns:
            Payload of the event.
        """
        seen = []
        while True:
            event, args = self.q.get(timeout=timeout)
            seen.append(event)
            if event == name:
                return args
            if event == "error":
                pytest.fail(f"error event {args} while waiting for {name}; seen {seen}")


class FakeSecrets:
    """Protected storage in memory; ``error`` makes every access fail."""

    def __init__(self):
        """Start empty."""
        self.value = None
        self.error = None
        self.locked = False
        self.reads = 0
        self.questions = 0

    def _check(self):
        """Raise the error set by the test."""
        if self.error:
            raise self.error

    def read(self, ask):
        """Return the stored text or None; asking releases the storage."""
        from wattfish.secretstore import SecretsLockedError

        self.reads += 1
        if self.locked and not ask:
            raise SecretsLockedError("locked", 60)
        self.questions += self.locked
        self._check()
        self.locked = False
        return self.value

    def write(self, value):
        """Replace the stored text."""
        self._check()
        self.value = value

    def delete(self):
        """Forget the stored text."""
        self._check()
        self.value = None


@pytest.fixture
def backend(tmp_path):
    """Backend with empty configuration and its events, without delays."""
    events = Events()
    b = Backend(store=ConfigStore(tmp_path), sender=events, secrets=FakeSecrets())
    b.post_command_delay = 0
    yield b, events
    b.shutdown()


def test_login_status_and_command(backend):
    """Login reports vehicle and status, a command changes the status."""
    b, events = backend
    assert b.startup()["configured"] is False
    b.login("demo", {"username": "me", "password": "pw"})
    vehicles = events.wait_for("loggedIn")[0]
    assert vehicles[0]["id"] == "DEMO0000000000001"
    meta = events.wait_for("vehicle")[0]
    assert "climate" in meta["features"] and meta["limits"]["temp_max"] == 31
    status, fresh = events.wait_for("status")
    assert status["locked"] is True and fresh is False
    assert b.startup()["configured"] is True

    b.run_command({"type": "unlock"})
    assert events.wait_for("commandDone") == ("unlock",)
    assert events.wait_for("status")[0]["locked"] is False


def test_login_failure_reports_auth_error(backend):
    """A wrong password reports ``auth`` and stores nothing."""
    b, events = backend
    b.login("demo", {"username": "me", "password": "wrong"})
    while True:
        event, args = events.q.get(timeout=5)
        if event == "error":
            assert args[0] == "auth" and args[1] == "login"
            break
    assert not b.store.path.exists()


def test_logout_clears_config(backend):
    """Logout deletes the login data."""
    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    b.logout()
    events.wait_for("loggedOut")
    assert not b.store.path.exists()


def test_cli_exec_and_schedule(tmp_path, monkeypatch, capsys):
    """The CLI runs commands and timers; a one-shot timer is disabled after it."""
    monkeypatch.setenv("WATTFISH_CONFIG_DIR", str(tmp_path))
    store = ConfigStore(tmp_path)
    store.save(AppConfig(provider="demo", settings={"username": "me"}, vehicle_id="V"))

    assert cli.main(["exec", json.dumps({"type": "climate", "on": True, "temperature_c": 21})]) == 0
    assert "climate: ok" in capsys.readouterr().out

    s = Schedule(vehicle_id="V", time="06:30", weekdays=(),
                 commands=[ClimateCommand(on=True, temperature_c=22)])
    ScheduleStore(store.schedules_path).upsert(s)
    assert cli.main(["run-schedule", s.id]) == 0
    done = ScheduleStore(store.schedules_path).get(s.id)
    assert done.last_result == "ok" and done.enabled is False  # one-shot


def test_cli_unconfigured(tmp_path, monkeypatch):
    """Without login data the CLI ends with an error."""
    monkeypatch.setenv("WATTFISH_CONFIG_DIR", str(tmp_path))
    assert cli.main(["status"]) == 1


def test_cli_login_saves_config(tmp_path, monkeypatch, capsys):
    """The CLI login stores the only vehicle, but never the password."""
    monkeypatch.setenv("WATTFISH_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "pw")
    assert cli.main(["login", "--provider", "demo", "--username", "me"]) == 0
    config = ConfigStore(tmp_path).load()
    assert config.provider == "demo" and config.vehicle_id == "DEMO0000000000001"
    assert config.settings == {"username": "me", "region": "mg_eu"}
    assert config.has_password and '"pw"' not in (tmp_path / "config.json").read_text()
    assert cli.main(["status"]) == 1
    assert "password_locked" in capsys.readouterr().err


def test_cli_login_refused_if_password_required(tmp_path, monkeypatch, capsys):
    """The CLI does not ask for a password it cannot store."""
    monkeypatch.setenv("WATTFISH_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr("getpass.getpass", lambda prompt="": pytest.fail("asked"))
    assert cli.main(["login", "--username", "me"]) == 1
    assert "log in with the app" in capsys.readouterr().err


def test_cli_works_only_while_allowed(backend, tmp_path, monkeypatch, capsys):
    """Allowing stores the password for the CLI, forbidding deletes it again."""
    monkeypatch.setenv("WATTFISH_CONFIG_DIR", str(tmp_path))
    b, _ = _logged_in(backend)
    file = tmp_path / "cli-login.json"
    assert b.startup()["cli_allowed"] is False and not file.exists()
    assert cli.main(["status"]) == 1
    assert "Settings > Command line" in capsys.readouterr().err
    assert b.set_cli_allowed(True) == {"allowed": True, "code": ""}
    assert b.startup()["cli_allowed"] is True and file.stat().st_mode & 0o777 == 0o600
    assert all("s3cret" not in p.read_text() for p in tmp_path.iterdir())
    assert cli.main(["status"]) == 0
    original = json.loads(file.read_text())["data"]
    for damaged in ("", "x", "AAAA", original[:-8], "A" + original[1:] if original[0] != "A" else "B" + original[1:]):
        file.write_text(json.dumps({"data": damaged}))
        assert b.store.load_cli_password() is None
    assert b.set_cli_allowed(False) == {"allowed": False, "code": ""}
    assert not file.exists() and "s3cret" in b.secrets.value
    assert cli.main(["status"]) == 1


def test_cli_password_follows_login_and_logout(backend):
    """A new login replaces the copy for the CLI, a logout deletes it."""
    b, events = _logged_in(backend)
    b.set_cli_allowed(True)
    b.login("demo", {"username": "me", "password": "new"})
    events.wait_for("status")
    assert b.store.load_cli_password() == {"password": "new"}
    b.logout()
    events.wait_for("loggedOut")
    assert not b.store.cli_allowed()


def test_cli_cannot_be_allowed_before_release(backend, tmp_path):
    """After a restart the password has to be released first; forbidding works."""
    b, _ = _logged_in(backend)
    b.set_cli_allowed(True)
    b2, _ = _restarted(tmp_path, b.secrets)
    try:
        assert b2.set_cli_allowed(False) == {"allowed": False, "code": ""}
        assert b2.set_cli_allowed(True) == {"allowed": False, "code": "password_release"}
    finally:
        b2.shutdown()


def test_cli_password_without_login_is_deleted(tmp_path):
    """A copy of the password that belongs to no login does not stay."""
    store = ConfigStore(tmp_path)
    store.save_cli_password({"password": "x"})
    b, _ = _restarted(tmp_path, FakeSecrets())
    b.shutdown()
    assert not store.cli_path.exists()


def _error(events, timeout=5):
    """Skip events until an error arrives; a successful command fails the test.

    Args:
        events: Recorded events of the backend.
        timeout: Seconds to wait for each event.

    Returns:
        Payload of the error event.
    """
    while True:
        event, args = events.q.get(timeout=timeout)
        if event == "error":
            return args
        if event == "commandDone":
            pytest.fail(f"command ran: {args}")


def test_security_code_protects_unlock(backend):
    """Unlock and tailgate need the code, locking does not."""
    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    assert b.set_pin("2468")["ok"] and b.startup()["pin_set"] is True

    b.run_command({"type": "unlock"})
    assert _error(events)[:2] == ("pin_required", "unlock")
    b.run_command({"type": "tailgate"}, "1111")
    assert _error(events)[:2] == ("pin_wrong", "tailgate")

    b.run_command({"type": "lock"})  # not security relevant
    assert events.wait_for("commandDone") == ("lock",)
    b.run_command({"type": "unlock"}, "2468")
    assert events.wait_for("commandDone") == ("unlock",)

    result = b.clear_pin("0000")
    assert result["ok"] is False and result["code"] == "pin_wrong"
    assert b.clear_pin("2468")["ok"] and not b.security_status()["pin_set"]


def test_schedule_rejects_unlock():
    """Commands that open the vehicle are not allowed in timers."""
    from wattfish.core.commands import UnlockCommand

    with pytest.raises(ValueError):
        Schedule(vehicle_id="V", time="07:00", commands=[UnlockCommand()])


def test_cli_exec_needs_pin(tmp_path, monkeypatch):
    """The CLI checks the security code as well."""
    from wattfish.security import PinStore

    monkeypatch.setenv("WATTFISH_CONFIG_DIR", str(tmp_path))
    ConfigStore(tmp_path).save(AppConfig(provider="demo", settings={"username": "me"}, vehicle_id="V"))
    PinStore(tmp_path / "security.json").set_pin("1357")
    assert cli.main(["exec", '{"type": "unlock"}', "--pin", "9999"]) == 1
    assert cli.main(["exec", '{"type": "unlock"}', "--pin", "1357"]) == 0
    assert cli.main(["exec", '{"type": "lock"}']) == 0


def _status_events(events, until="commandDone", extra=1, timeout=5):
    """Collect status events up to `until` plus `extra` further status events.

    Args:
        events: Recorded events of the backend.
        until: Event after which further status events are counted.
        extra: Number of status events to wait for after it.
        timeout: Seconds to wait for each event.

    Returns:
        Payloads of all status events.
    """
    seen, after = [], 0
    reached = False
    while True:
        event, args = events.q.get(timeout=timeout)
        if event == "error":
            pytest.fail(f"unexpected error {args}")
        if event == until:
            reached = True
        elif event == "status":
            seen.append(args)
            if reached:
                after += 1
                if after >= extra:
                    return seen


def test_command_triggers_live_status(backend):
    """After a command the UI gets a live status with the new state."""
    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    b.run_command({"type": "climate", "on": True, "temperature_c": 21})
    status, fresh = _status_events(events)[-1]
    assert fresh is True and status["climate_on"] is True


def test_partial_status_keeps_known_values(backend):
    """Values missing in the cached status are not cleared."""
    from wattfish.core.models import VehicleStatus

    b, events = backend
    b.login("demo", {"username": "me"})
    first, _ = events.wait_for("status")
    assert first["odometer_km"] == 12345.6

    provider = b.provider

    async def cached_only(vehicle_id, *, fresh):  # server cache lacks some values
        """Stand-in for a reduced cached status."""
        return VehicleStatus(soc=50.0, locked=False, timestamp=1)

    provider.get_status = cached_only
    b.refresh(False)
    status, _ = events.wait_for("status")
    assert status["soc"] == 50.0 and status["locked"] is False
    assert status["odometer_km"] == 12345.6          # kept from the full status
    assert status["interior_temp"] == first["interior_temp"]


def test_failed_live_status_after_command_falls_back(backend):
    """If the live read fails, the cached status is used without an error."""
    from wattfish.core.errors import VehicleUnreachableError

    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    provider = b.provider
    original = provider.get_status

    async def flaky(vehicle_id, *, fresh):
        """Stand-in whose live read always fails."""
        if fresh:
            raise VehicleUnreachableError("asleep")
        status = await original(vehicle_id, fresh=False)
        return replace(status, timestamp=status.timestamp + 60)   # newer than known

    provider.get_status = flaky
    original_lock = provider.lock

    async def lock_without_reply_status(vehicle_id):     # forces the status read
        """Lock without returning a status."""
        await original_lock(vehicle_id)
        return None

    provider.lock = lock_without_reply_status
    b.run_command({"type": "lock"})
    status, fresh = _status_events(events)[-1]   # fails the test on an error event
    assert fresh is False and status["locked"] is True


def _collect(events, *, until_status=True, timeout=5):
    """Events until the next status event (or until the queue stays empty).

    Args:
        events: Recorded events of the backend.
        until_status: False = only stop when no more events arrive.
        timeout: Seconds without event after which the queue counts as empty.

    Returns:
        List of (event, payload).
    """
    seen = []
    while True:
        try:
            event, args = events.q.get(timeout=timeout)
        except queue.Empty:
            return seen
        seen.append((event, args))
        if until_status and event == "status":
            return seen


def _until_result(events, timeout=5):
    """Events until the command's outcome (commandDone or error).

    Args:
        events: Recorded events of the backend.
        timeout: Seconds to wait for each event.

    Returns:
        List of (event, payload) incl. the outcome.
    """
    seen = []
    while True:
        event, args = events.q.get(timeout=timeout)
        seen.append((event, args))
        if event in ("commandDone", "error"):
            return seen


def _failing_lock(provider, *, executed):
    """Make the lock command of the demo vehicle fail.

    Args:
        provider: Demo provider, changed in place.
        executed: Whether the car locks in spite of the error.
    """
    from wattfish.core.errors import ProviderError

    async def lock(vehicle_id):
        """Stand-in that reports an error, with or without locking."""
        if executed:
            provider.status.locked = True               # the car did lock ...
        raise ProviderError("API call POST /vehicle/control failed unexpectedly")

    provider.status.locked = False
    provider.lock = lock


def test_failed_command_confirmed_by_status_counts_as_success(backend):
    """Server reports an error (e.g. 500), but the car executed the command."""
    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    _failing_lock(b.provider, executed=True)
    b.run_command({"type": "lock"})
    seen = _until_result(events)
    names = [e for e, _ in seen]
    assert names[-1] == "commandDone" and "error" not in names
    status, fresh = next(a for e, a in seen if e == "status")
    assert fresh is True and status["locked"] is True     # status read before deciding


def test_failed_command_not_executed_reports_error(backend):
    """The error is reported after the status did not confirm the command."""
    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    _failing_lock(b.provider, executed=False)
    b.run_command({"type": "lock"})
    seen = _until_result(events)
    names = [e for e, _ in seen]
    assert "status" in names and names.index("status") < names.index("error")
    assert seen[-1][1][:2] == ("provider_error", "lock")


def test_failed_command_without_new_status_reports_error(backend):
    """The status from before the command must not confirm it."""
    from wattfish.core.errors import VehicleUnreachableError

    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    provider = b.provider
    provider.status.locked = True                         # already locked before

    async def lock(vehicle_id):
        """Stand-in that times out."""
        raise VehicleUnreachableError("timeout")

    async def no_status(vehicle_id, *, fresh):
        """Stand-in for a car that cannot be read."""
        raise VehicleUnreachableError("asleep")

    provider.lock = lock
    provider.get_status = no_status
    b.run_command({"type": "lock"})
    seen = _until_result(events)
    assert seen[-1] == ("error", ("unreachable", "lock", "timeout"))


@pytest.mark.parametrize("case", ["wrong_pin", "not_supported", "auth"])
def test_unsent_command_does_not_read_status(backend, case):
    """Commands that were never sent only report their error.

    Args:
        backend: Fixture.
        case: Reason why the command is not sent.
    """
    from wattfish.core.errors import AuthError, NotSupportedError

    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    provider = b.provider
    if case == "wrong_pin":
        b.set_pin("2468")
        command, pin = {"type": "unlock"}, "1111"
    else:
        exc = NotSupportedError("defrost") if case == "not_supported" else AuthError("expired")

        async def fail(vehicle_id):
            """Stand-in that raises the error of the case."""
            raise exc

        provider.defrost = fail
        command, pin = {"type": "defrost"}, None
    b.run_command(command, pin)
    seen = _collect(events, until_status=False, timeout=1)
    names = [e for e, _ in seen]
    assert "error" in names
    assert "status" not in names and "commandDone" not in names


def test_vehicle_meta_resent_when_features_change(backend):
    """The vehicle event is repeated only if a status changed the features."""
    b, events = backend
    b.login("demo", {"username": "me"})
    meta = events.wait_for("vehicle")[0]
    events.wait_for("status")
    provider = b.provider
    original = provider.capabilities
    learned = {"value": False}

    async def get_status(vehicle_id, *, fresh):    # status reveals a new feature
        """Stand-in whose status reveals a new feature."""
        learned["value"] = True
        return provider.status

    def capabilities(vehicle_id):
        """Stand-in that offers seat heating only after the status was read."""
        features = set(original(vehicle_id))
        return features if learned["value"] else features - {
            next(f for f in features if f.value == "seat_heating_front")}

    provider.capabilities = capabilities
    provider.get_status = get_status
    b._meta["features"] = sorted(f.value for f in capabilities(meta["id"]))  # state before
    b.refresh(False)
    updated = events.wait_for("vehicle")[0]
    assert "seat_heating_front" in updated["features"]
    assert updated["name"] == meta["name"]              # description kept

    b.refresh(False)                                     # unchanged -> not sent again
    seen = _collect(events, until_status=False, timeout=1)
    assert "vehicle" not in [e for e, _ in seen]


def test_confirming_reply_status_skips_status_read(backend):
    """The command's reply shows the new state: no further status request."""
    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    provider = b.provider
    calls = []
    original = provider.get_status

    async def counting(vehicle_id, *, fresh):
        """Record the request and pass it on."""
        calls.append(fresh)
        return await original(vehicle_id, fresh=fresh)

    provider.get_status = counting
    b.run_command({"type": "unlock"})
    assert events.wait_for("commandDone") == ("unlock",)
    status, fresh = events.wait_for("status")
    assert status["locked"] is False and fresh is True
    assert calls == []                                       # no extra request


def test_unclear_reply_status_reads_status(backend):
    """The reply does not show the requested state: read the status."""
    from wattfish.core.models import VehicleStatus

    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    provider = b.provider
    calls = []
    original = provider.get_status

    async def lock_with_stale_reply(vehicle_id):
        """Lock, but reply with the old state."""
        provider.status.locked = True
        return VehicleStatus(locked=False)                   # reply not (yet) updated

    async def counting(vehicle_id, *, fresh):
        """Record the request and pass it on."""
        calls.append(fresh)
        return await original(vehicle_id, fresh=fresh)

    provider.status.locked = False
    provider.lock = lock_with_stale_reply
    provider.get_status = counting
    b.run_command({"type": "lock"})
    events.wait_for("commandDone")
    status, fresh = events.wait_for("status")
    assert calls == [True] and status["locked"] is True


# ---- sync(): app back in the foreground --------------------------------------
def _sync(b):
    """Run a sync on the background loop and wait for it.

    Args:
        b: Backend to sync.
    """
    asyncio.run_coroutine_threadsafe(b._sync(), b.loop).result(timeout=5)


def _drain(events):
    """Take all events recorded so far.

    Args:
        events: Recorded events of the backend.

    Returns:
        List of (event, payload).
    """
    seen = []
    while not events.q.empty():
        seen.append(events.q.get())
    return seen


def test_login_without_vehicle(backend, monkeypatch):
    """An account without vehicles logs in, but nothing is selected or read."""
    from wattfish.providers.fake.provider import FakeProvider

    async def no_vehicles(self):
        """Answer of an account that no car is linked to."""
        return []

    monkeypatch.setattr(FakeProvider, "list_vehicles", no_vehicles)
    b, events = backend
    b.login("demo", {"username": "me"})
    assert events.wait_for("loggedIn") == ([],)
    assert not {"vehicle", "status", "error"} & {name for name, _ in _collect(events, timeout=0.5)}
    assert b.startup()["configured"] is False


@pytest.fixture
def synced(backend):
    """Logged in, live status with data time 1000, scripted cached status."""
    from wattfish.core.models import VehicleStatus

    b, events = backend
    b.login("demo", {"username": "me"})
    _collect(events)
    while b._active:
        pass
    live = VehicleStatus(soc=60.0, locked=True, climate_on=True, charging=True,
                         charging_power_kw=4.6, interior_temp=20.0, odometer_km=100.0,
                         seat_heating={"front_left": 2}, timestamp=1000)
    b._status = None
    b._apply_status(live, fresh=True)
    b.sync_min_interval = 0
    _drain(events)
    calls = []

    def script(result):
        """Define the outcome of the next status reads.

        Args:
            result: Status to return or exception to raise.
        """
        async def get_status(vehicle_id, *, fresh):
            """Record the request and return or raise the scripted result."""
            calls.append(fresh)
            if isinstance(result, Exception):
                raise result
            return result
        b.provider.get_status = get_status

    return b, events, script, calls


def test_sync_takes_newer_cached_status_and_drops_outdated_values(synced):
    """Much newer cached data replaces everything except the odometer."""
    from wattfish.core.models import VehicleStatus

    b, events, script, calls = synced
    script(VehicleStatus(soc=80.0, locked=False, climate_on=False, timestamp=9000))
    _sync(b)
    sent = _drain(events)
    assert calls == [False]                                  # never wakes the car
    assert "busy" not in [e for e, _ in sent]
    status, fresh = next(a for e, a in sent if e == "status")
    assert fresh is False and status["timestamp"] == 9000
    assert status["soc"] == 80.0 and status["locked"] is False
    assert status["charging"] is None and status["charging_power_kw"] is None
    assert status["interior_temp"] is None and status["seat_heating"] == {}
    assert status["odometer_km"] == 100.0


def test_sync_keeps_live_values_while_they_are_recent(synced):
    """Live values survive up to 10 minutes, counted from the live status."""
    from wattfish.core.models import VehicleStatus

    b, _, script, _ = synced
    script(VehicleStatus(soc=61.0, timestamp=1600))
    _sync(b)
    assert b._status.soc == 61.0 and b._status.interior_temp == 20.0
    script(VehicleStatus(soc=62.0, timestamp=1601))          # measured from the live status
    _sync(b)
    assert b._status.soc == 62.0 and b._status.interior_temp is None


@pytest.mark.parametrize("timestamp", [900, 1000, None])
def test_sync_ignores_lagging_cached_status(synced, timestamp):
    """Cached data that is not newer changes nothing.

    Args:
        synced: Fixture.
        timestamp: Data time of the cached status (the known one has 1000).
    """
    from wattfish.core.models import VehicleStatus

    b, events, script, calls = synced
    script(VehicleStatus(climate_on=False, timestamp=timestamp))
    _sync(b)
    assert calls == [False] and _drain(events) == []
    assert b._status.climate_on is True


@pytest.mark.parametrize("code", ["unreachable", "auth", "internal"])
def test_sync_errors_are_silent(synced, code):
    """A failed sync sends no event and does not block the next one.

    Args:
        synced: Fixture.
        code: Kind of error the status read raises.
    """
    from wattfish.core.errors import AuthError, VehicleUnreachableError

    b, events, script, calls = synced
    script({"unreachable": VehicleUnreachableError("offline"), "auth": AuthError("x"),
            "internal": ValueError("x")}[code])
    _sync(b)
    assert calls == [False] and _drain(events) == []
    _sync(b)                                                 # not blocked afterwards
    assert len(calls) == 2


def test_sync_skipped_when_recent_busy_or_logged_out(synced):
    """No request shortly after a read, during an operation or when logged out."""
    from wattfish.core.models import VehicleStatus

    b, _, script, calls = synced
    script(VehicleStatus(timestamp=9000))
    b.sync_min_interval = 60
    _sync(b)
    b.sync_min_interval = 0
    b._active = 1
    _sync(b)
    b._active = 0
    b.config = AppConfig()
    _sync(b)
    assert calls == []


def test_sync_result_after_logout_is_dropped(synced):
    """A result that arrives after the logout is ignored."""
    from wattfish.core.models import VehicleStatus

    b, events, _, _ = synced

    async def logged_out_meanwhile(vehicle_id, *, fresh):
        """Stand-in during which the user logs out."""
        b.provider = None
        return VehicleStatus(timestamp=9000)

    b.provider.get_status = logged_out_meanwhile
    _sync(b)
    assert _drain(events) == []


def test_sync_repeats_failed_app_start(synced):
    """If the app start failed, sync announces the vehicle."""
    b, events, _, _ = synced
    b._meta = None
    _sync(b)
    assert [e for e, _ in _drain(events)][:2] == ["vehicle", "status"]


def test_position_survives_partial_and_cached_status(synced):
    """The cache has no position: the known one stays with its own time."""
    from wattfish.core.models import VehicleStatus

    b, _, script, _ = synced
    b._apply_status(VehicleStatus(latitude=52.5, longitude=13.4, position_timestamp=990,
                                  gps_fix=True, gps_satellites=8, timestamp=1000), fresh=True)
    script(VehicleStatus(soc=80.0, timestamp=9000))
    _sync(b)
    assert b._status.timestamp == 9000 and b._status.interior_temp is None
    assert (b._status.latitude, b._status.position_timestamp) == (52.5, 990)
    # a new position without a time must not inherit the old time
    merged = b._status.merged_with(VehicleStatus(latitude=48.1, longitude=11.5))
    assert merged.latitude == 48.1
    assert merged.position_timestamp is None and merged.gps_satellites is None


def test_show_map_preference(tmp_path):
    """The map is allowed by default; the choice is stored and survives logout."""
    store = ConfigStore(tmp_path / "cfg")
    b = Backend(store=store, sender=lambda *a: None)
    try:
        assert b.startup()["show_map"] is True
        assert b.set_show_map(False) is False
        assert b.startup()["show_map"] is False
        b.set_api_log(True)                       # other preferences do not reset it
        assert store.load_preferences() == {"api_log": True, "show_map": False}
        b.set_api_log(False)
    finally:
        b.shutdown()
    store.clear()
    assert store.load_preferences()["show_map"] is False


# ---- failures: no network, overlapping operations, damaged files -------------
def test_old_cached_status_does_not_confirm_failed_command(backend):
    """Lock failed, the car is unreachable: "locked" from the server is no proof."""
    from wattfish.core.errors import VehicleUnreachableError
    from wattfish.core.models import VehicleStatus

    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    newer = b._status.timestamp + 60

    async def lock(vehicle_id):
        """Stand-in for a command without answer."""
        raise VehicleUnreachableError("no reply")

    async def cached_only(vehicle_id, *, fresh):
        """Stand-in for a car that cannot be read live."""
        if fresh:
            raise VehicleUnreachableError("asleep")
        return VehicleStatus(locked=True, timestamp=newer)

    b.provider.lock = lock
    b.provider.get_status = cached_only
    b.run_command({"type": "lock"})
    assert _until_result(events)[-1] == ("error", ("unreachable", "lock", "no reply"))


def test_refresh_after_offline_start_sends_vehicle(backend):
    """Started without network: the next refresh also brings name and features."""
    from wattfish.core.errors import NoConnectionError

    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    original = b.provider.list_vehicles

    async def offline():
        """Stand-in without network."""
        raise NoConnectionError("offline")

    b._meta = b._status = None
    b.provider.list_vehicles = offline
    b.resume()
    assert _until_result(events)[-1] == ("error", ("no_connection", "resume", "offline"))
    b.provider.list_vehicles = original
    b.refresh(True)
    assert events.wait_for("vehicle")[0]["features"]
    events.wait_for("status")


def test_operations_run_one_after_the_other(backend):
    """Commands neither overlap nor overtake each other."""
    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    provider, log = b.provider, []

    def slow(name, locked):
        """Create a stand-in command that takes a moment.

        Args:
            name: Name for the log.
            locked: Lock state after the command.
        """
        async def run(vehicle_id):
            """Record start and end."""
            log.append(name + " start")
            await asyncio.sleep(0.05)
            provider.status.locked = locked
            log.append(name + " end")
        return run

    provider.unlock, provider.lock = slow("unlock", False), slow("lock", True)
    b.run_command({"type": "unlock"})
    b.run_command({"type": "lock"})
    assert events.wait_for("commandDone") == ("unlock",)
    assert events.wait_for("commandDone") == ("lock",)
    assert log == ["unlock start", "unlock end", "lock start", "lock end"]


def test_logout_aborts_running_and_waiting_operations(backend):
    """Nothing but the end of the busy state arrives after the logout."""
    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    commands = []

    async def endless(vehicle_id, *, fresh):
        """Stand-in for a car that takes forever."""
        await asyncio.sleep(60)

    async def lock(vehicle_id):
        """Record the command."""
        commands.append("lock")

    b.provider.get_status = endless
    b.provider.lock = lock
    b.refresh(True)
    b.run_command({"type": "lock"})
    b.logout()
    events.wait_for("loggedOut")
    rest = _collect(events, until_status=False, timeout=0.3)
    assert {e for e, _ in rest} <= {"busy"}
    assert commands == [] and b._active == 0 and not b._tasks


def test_damaged_code_blocks_unlock_until_new_login(backend):
    """A damaged code file never opens the car; a new login removes it."""
    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    b.set_pin("2468")
    b.pins.path.write_text("")
    assert b.startup()["pin_set"] is True
    b.run_command({"type": "unlock"}, "2468")
    assert _until_result(events)[-1][1][0] == "pin_damaged"
    b.login("demo", {"username": "me"})
    events.wait_for("loggedIn")
    assert b.security_status()["pin_set"] is False


@pytest.mark.parametrize("content", [b"", b"null", b"[1]", b"\xff\xfe", b'{"settings": 5}'])
def test_damaged_config_means_logged_out(tmp_path, content):
    """The app starts with the login page instead of hanging.

    Args:
        tmp_path: Fixture.
        content: Damaged content of both files.
    """
    (tmp_path / "config.json").write_bytes(content)
    (tmp_path / "preferences.json").write_bytes(content)
    b = Backend(store=ConfigStore(tmp_path), sender=lambda *a: None)
    try:
        assert b.startup()["configured"] is False
    finally:
        b.shutdown()


# ---- protected storage of the password ---------------------------------------
LOGIN = {"username": "me", "password": "s3cret"}


def _restarted(tmp_path, secrets):
    """Start the app again with the same files and secrets.

    Args:
        tmp_path: Configuration directory.
        secrets: Protected storage of the first start.

    Returns:
        Backend and its events.
    """
    events = Events()
    return Backend(store=ConfigStore(tmp_path), sender=events, secrets=secrets), events


def _logged_in(backend):
    """Log in with a password and wait until everything is loaded.

    Args:
        backend: The fixture.

    Returns:
        Backend and its events.
    """
    b, events = backend
    b.login("demo", LOGIN)
    events.wait_for("status")
    return b, events


def test_password_only_in_protected_storage(backend, tmp_path):
    """No file contains the password; after a restart it is read once."""
    b, _ = _logged_in(backend)
    for path in tmp_path.iterdir():
        assert "s3cret" not in path.read_text()
    assert "s3cret" in b.secrets.value
    b2, events = _restarted(tmp_path, b.secrets)
    try:
        start = b2.startup()
        assert start["configured"] and not start["outdated"]
        assert start["settings"] == {"username": "me"}
        b2.resume()
        events.wait_for("status")
        b2.refresh()
        events.wait_for("status")
        assert b2.provider.settings["password"] == "s3cret" and b.secrets.reads == 1
    finally:
        b2.shutdown()


@pytest.mark.parametrize("content", [
    b'{"provider": "demo", "settings": {"username": "me", "password": "old"}, "vehicle_id": "V"}',
    b'{"settings": {"password": "old"',
])
def test_outdated_config_is_deleted(tmp_path, content):
    """Login data of 0.5.1 and older is deleted, the other files stay.

    Args:
        tmp_path: Fixture.
        content: Old or damaged content of config.json.
    """
    (tmp_path / "config.json").write_bytes(content)
    (tmp_path / "config.tmp").write_bytes(content)
    (tmp_path / "preferences.json").write_text('{"show_map": false}')
    b, _ = _restarted(tmp_path, FakeSecrets())
    try:
        start = b.startup()
        assert start["outdated"] and not start["configured"] and not start["show_map"]
        assert sorted(p.name for p in tmp_path.iterdir()) == ["preferences.json"]
    finally:
        b.shutdown()


def test_refused_release_can_be_repeated(backend, tmp_path):
    """Without the device lock the app reports it; nothing is asked silently."""
    from wattfish.secretstore import SecretsError

    b, _ = _logged_in(backend)
    b.secrets.locked = True
    b.secrets.error = SecretsError("refused", 11)
    b2, events = _restarted(tmp_path, b.secrets)
    try:
        b2.resume()
        assert _error(events)[0] == "password_release"
        b2.run_command({"type": "lock"})
        assert _error(events)[0] == "password_release"
        assert b.secrets.questions == 0
        b2.release_password()
        assert _error(events)[0] == "password_locked"
        reads = b.secrets.reads
        b2.sync_min_interval = 0
        asyncio.run_coroutine_threadsafe(b2._sync(), b2.loop).result(5)
        assert b.secrets.reads == reads
        b.secrets.error = None
        b2.release_password()
        events.wait_for("vehicle")
        events.wait_for("status")
        assert b.secrets.questions == 2
    finally:
        b2.shutdown()


@pytest.mark.parametrize("value", [None, "", "[]", '{"id": "other", "values": {"password": "x"}}'])
def test_missing_or_foreign_password_needs_login(backend, tmp_path, value):
    """Only the entry that belongs to the login data is used.

    Args:
        backend: Fixture.
        tmp_path: Fixture.
        value: Content of the protected storage.
    """
    b, _ = _logged_in(backend)
    b.secrets.value = value
    b2, events = _restarted(tmp_path, b.secrets)
    try:
        b2.resume()
        assert _error(events)[0] == "password_needed"
    finally:
        b2.shutdown()


def test_password_not_saved_is_valid_until_exit(backend, tmp_path):
    """If storing fails, the app works, but asks for the password next time."""
    from wattfish.secretstore import SecretsError

    b, events = backend
    b.secrets.error = SecretsError("no service")
    b.login("demo", LOGIN)
    assert _error(events)[:2] == ("password_not_saved", "savePassword")
    events.wait_for("status")
    assert "s3cret" not in b.store.path.read_text()
    b2, events2 = _restarted(tmp_path, b.secrets)
    try:
        b2.resume()
        assert _error(events2)[0] == "password_needed" and b.secrets.reads == 0
    finally:
        b2.shutdown()


@pytest.mark.parametrize("fails", [False, True])
def test_logout_deletes_password(backend, fails):
    """Logout removes the password and tells if that did not work.

    Args:
        backend: Fixture.
        fails: Whether the protected storage refuses.
    """
    from wattfish.secretstore import SecretsError

    b, events = _logged_in(backend)
    b.secrets.error = SecretsError("refused", 11) if fails else None
    b.logout()
    assert events.wait_for("loggedOut") == (not fails,)
    assert (b.secrets.value is None) is not fails
    assert not b.store.path.exists() and b._passwords is None


def test_missing_library_is_a_secrets_error(monkeypatch):
    """Without Sailfish Secrets every access raises the documented error."""
    from wattfish import secretstore

    monkeypatch.setattr(secretstore, "LIBRARY", "libdoesnotexist.so.0")
    with pytest.raises(secretstore.SecretsError):
        secretstore.SecretStore().read(False)


def test_secretstore_error_codes(monkeypatch):
    """"Nothing stored" is no error when reading, a refusal is one."""
    from wattfish.secretstore import SecretsError, SecretsLockedError, SecretStore

    store = SecretStore()
    for code, missing in ((40, True), (43, True), (10, False), (11, False), (None, False)):
        def refuse(work, ask, code=code):
            """Stand-in for the service."""
            raise SecretsError("x", code)

        monkeypatch.setattr(store, "_connected", refuse)
        if missing:
            assert store.read(True) is None
        else:
            with pytest.raises(SecretsError):
                store.read(True)

    def locked(work, ask):
        """Stand-in for the service before the release."""
        raise SecretsError("x", 60)

    monkeypatch.setattr(store, "_connected", locked)
    with pytest.raises(SecretsLockedError):
        store.read(False)


def _demo_session(backend):
    """Log in to the demo vehicle and skip the events of the login.

    Args:
        backend: Value of the ``backend`` fixture.

    Returns:
        Backend and its events.
    """
    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    return b, events


def test_charging_is_confirmed_by_status(backend):
    """Charging counts as started after the live status shows it."""
    b, events = _demo_session(backend)
    b.run_command({"type": "charging", "on": True})
    seen = _until_result(events)
    names = [e for e, _ in seen]
    assert names[-1] == "commandDone" and names.count("status") == 1
    status = next(a[0] for e, a in seen if e == "status")
    assert status["charging"] is True and status["charging_minutes_left"] == 100


def test_charging_may_start_late(backend):
    """A second status read is done if charging has not started yet."""
    b, events = _demo_session(backend)
    provider, reads = b.provider, []
    get_status = provider.get_status

    async def late(vehicle_id, *, fresh):
        """Report charging only from the second read on."""
        status = await get_status(vehicle_id, fresh=fresh)
        reads.append(fresh)
        if len(reads) == 1:
            status.charging = False
        return status

    provider.get_status = late
    b.run_command({"type": "charging", "on": True})
    assert _until_result(events)[-1] == ("commandDone", ("charging",))
    assert reads == [True, True]


def test_ignored_charging_command_is_reported(backend):
    """Accepted by the server but without effect: error instead of success."""
    b, events = _demo_session(backend)

    async def ignored(vehicle_id, on):
        """Accept the command without doing anything."""

    b.provider.set_charging = ignored
    b.run_command({"type": "charging", "on": True})
    seen = _until_result(events)
    assert seen[-1][0] == "error" and seen[-1][1][:2] == ("not_confirmed", "charging")
    assert "commandDone" not in [e for e, _ in seen]


def test_charging_without_readable_state_counts_as_success(backend):
    """No charging data after the command: the server's success is trusted."""
    b, events = _demo_session(backend)
    b.provider.status.charging = None

    async def accepted(vehicle_id, on):
        """Accept the command; the state stays unknown."""

    b.provider.set_charging = accepted
    b.run_command({"type": "charging", "on": False})
    assert _until_result(events)[-1] == ("commandDone", ("charging",))


def test_settle_time_extends_the_delay(backend, monkeypatch):
    """Charging waits longer than other commands before the status is read."""
    b, events = _demo_session(backend)
    b.post_command_delay = 0.01
    b.provider.delay = 0
    waits, sleep = [], asyncio.sleep

    async def record(seconds):
        """Record the time instead of waiting."""
        waits.append(seconds)
        await sleep(0)

    monkeypatch.setattr("wattfish.backend.asyncio.sleep", record)
    b.run_command({"type": "charging", "on": True})
    _until_result(events)
    assert waits == [10.0]
