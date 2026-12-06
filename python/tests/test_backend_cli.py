import json
import queue

import pytest

from wattfish import cli
from wattfish.backend import Backend
from wattfish.config import AppConfig, ConfigStore
from wattfish.core.commands import ClimateCommand
from wattfish.core.schedule import Schedule, ScheduleStore


class Events:
    def __init__(self):
        self.q = queue.Queue()

    def __call__(self, event, *args):
        self.q.put((event, args))

    def wait_for(self, name, timeout=5):
        seen = []
        while True:
            event, args = self.q.get(timeout=timeout)
            seen.append(event)
            if event == name:
                return args
            if event == "error":
                pytest.fail(f"error event {args} while waiting for {name}; seen {seen}")


@pytest.fixture
def backend(tmp_path):
    events = Events()
    b = Backend(store=ConfigStore(tmp_path), sender=events)
    b.post_command_delay = 0
    yield b, events
    b.shutdown()


def test_login_status_and_command(backend):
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
    b, events = backend
    b.login("demo", {"username": "me", "password": "wrong"})
    while True:
        event, args = events.q.get(timeout=5)
        if event == "error":
            assert args[0] == "auth" and args[1] == "login"
            break
    assert not b.store.path.exists()


def test_logout_clears_config(backend):
    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    b.logout()
    events.wait_for("loggedOut")
    assert not b.store.path.exists()


def test_cli_exec_and_schedule(tmp_path, monkeypatch, capsys):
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


def test_migrate_legacy_config(tmp_path, monkeypatch):
    from wattfish.config import migrate_legacy_config

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    legacy = tmp_path / "org.mg4app" / "mg4app"
    legacy.mkdir(parents=True)
    (legacy / "config.json").write_text('{"provider": "demo"}')
    (legacy / "security.json").write_text("{}")
    target = tmp_path / "org.wattfish" / "wattfish"
    assert migrate_legacy_config(target) == ["config.json", "security.json"]
    assert (target / "config.json").read_text() == '{"provider": "demo"}'
    assert migrate_legacy_config(target) == []          # never overwrites
    assert (legacy / "config.json").exists()            # old data untouched


def test_cli_unconfigured(tmp_path, monkeypatch):
    monkeypatch.setenv("WATTFISH_CONFIG_DIR", str(tmp_path))
    assert cli.main(["status"]) == 1


def test_cli_login_saves_config(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("WATTFISH_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "pw")
    assert cli.main(["login", "--provider", "demo", "--username", "me"]) == 0
    config = ConfigStore(tmp_path).load()
    assert config.provider == "demo" and config.vehicle_id == "DEMO0000000000001"
    assert config.settings["password"] == "pw"


def _error(events, timeout=5):
    while True:
        event, args = events.q.get(timeout=timeout)
        if event == "error":
            return args
        if event == "commandDone":
            pytest.fail(f"command ran: {args}")


def test_security_code_protects_unlock(backend):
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
    from wattfish.core.commands import UnlockCommand

    with pytest.raises(ValueError):
        Schedule(vehicle_id="V", time="07:00", commands=[UnlockCommand()])


def test_cli_exec_needs_pin(tmp_path, monkeypatch):
    from wattfish.security import PinStore

    monkeypatch.setenv("WATTFISH_CONFIG_DIR", str(tmp_path))
    ConfigStore(tmp_path).save(AppConfig(provider="demo", settings={"username": "me"}, vehicle_id="V"))
    PinStore(tmp_path / "security.json").set_pin("1357")
    assert cli.main(["exec", '{"type": "unlock"}', "--pin", "9999"]) == 1
    assert cli.main(["exec", '{"type": "unlock"}', "--pin", "1357"]) == 0
    assert cli.main(["exec", '{"type": "lock"}']) == 0


def _status_events(events, until="commandDone", extra=1, timeout=5):
    """Collect status events up to `until` plus `extra` further status events."""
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
    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    b.run_command({"type": "climate", "on": True, "temperature_c": 21})
    status, fresh = _status_events(events)[-1]
    assert fresh is True and status["climate_on"] is True


def test_partial_status_keeps_known_values(backend):
    from wattfish.core.models import VehicleStatus

    b, events = backend
    b.login("demo", {"username": "me"})
    first, _ = events.wait_for("status")
    assert first["odometer_km"] == 12345.6

    provider = b.provider

    async def cached_only(vehicle_id, *, fresh):  # server cache lacks some values
        return VehicleStatus(soc=50.0, locked=False, timestamp=1)

    provider.get_status = cached_only
    b.refresh(False)
    status, _ = events.wait_for("status")
    assert status["soc"] == 50.0 and status["locked"] is False
    assert status["odometer_km"] == 12345.6          # kept from the full status
    assert status["interior_temp"] == first["interior_temp"]


def test_failed_live_status_after_command_falls_back(backend):
    from wattfish.core.errors import VehicleUnreachableError

    b, events = backend
    b.login("demo", {"username": "me"})
    events.wait_for("status")
    provider = b.provider
    original = provider.get_status

    async def flaky(vehicle_id, *, fresh):
        if fresh:
            raise VehicleUnreachableError("asleep")
        return await original(vehicle_id, fresh=False)

    provider.get_status = flaky
    original_lock = provider.lock

    async def lock_without_reply_status(vehicle_id):     # forces the status read
        await original_lock(vehicle_id)
        return None

    provider.lock = lock_without_reply_status
    b.run_command({"type": "lock"})
    status, fresh = _status_events(events)[-1]   # fails the test on an error event
    assert fresh is False and status["locked"] is True


def _collect(events, *, until_status=True, timeout=5):
    """Events until the next status event (or until the queue stays empty)."""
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
    """Events until the command's outcome (commandDone or error)."""
    seen = []
    while True:
        event, args = events.q.get(timeout=timeout)
        seen.append((event, args))
        if event in ("commandDone", "error"):
            return seen


def _failing_lock(provider, *, executed):
    from wattfish.core.errors import ProviderError

    async def lock(vehicle_id):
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
        raise VehicleUnreachableError("timeout")

    async def no_status(vehicle_id, *, fresh):
        raise VehicleUnreachableError("asleep")

    provider.lock = lock
    provider.get_status = no_status
    b.run_command({"type": "lock"})
    seen = _until_result(events)
    assert seen[-1] == ("error", ("unreachable", "lock", "timeout"))


@pytest.mark.parametrize("case", ["wrong_pin", "not_supported", "auth"])
def test_unsent_command_does_not_read_status(backend, case):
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
            raise exc

        provider.defrost = fail
        command, pin = {"type": "defrost"}, None
    b.run_command(command, pin)
    seen = _collect(events, until_status=False, timeout=1)
    names = [e for e, _ in seen]
    assert "error" in names
    assert "status" not in names and "commandDone" not in names


def test_vehicle_meta_resent_when_features_change(backend):
    b, events = backend
    b.login("demo", {"username": "me"})
    meta = events.wait_for("vehicle")[0]
    events.wait_for("status")
    provider = b.provider
    original = provider.capabilities
    learned = {"value": False}

    async def get_status(vehicle_id, *, fresh):    # status reveals a new feature
        learned["value"] = True
        return provider.status

    def capabilities(vehicle_id):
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
        provider.status.locked = True
        return VehicleStatus(locked=False)                   # reply not (yet) updated

    async def counting(vehicle_id, *, fresh):
        calls.append(fresh)
        return await original(vehicle_id, fresh=fresh)

    provider.status.locked = False
    provider.lock = lock_with_stale_reply
    provider.get_status = counting
    b.run_command({"type": "lock"})
    events.wait_for("commandDone")
    status, fresh = events.wait_for("status")
    assert calls == [True] and status["locked"] is True
