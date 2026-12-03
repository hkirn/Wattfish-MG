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
