import json
import queue

import pytest

from mg4app import cli
from mg4app.backend import Backend
from mg4app.config import AppConfig, ConfigStore
from mg4app.core.commands import ClimateCommand
from mg4app.core.schedule import Schedule, ScheduleStore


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
    monkeypatch.setenv("MG4APP_CONFIG_DIR", str(tmp_path))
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
    monkeypatch.setenv("MG4APP_CONFIG_DIR", str(tmp_path))
    assert cli.main(["status"]) == 1


def test_cli_login_saves_config(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("MG4APP_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "pw")
    assert cli.main(["login", "--provider", "demo", "--username", "me"]) == 0
    config = ConfigStore(tmp_path).load()
    assert config.provider == "demo" and config.vehicle_id == "DEMO0000000000001"
    assert config.settings["password"] == "pw"
