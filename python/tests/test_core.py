import asyncio
import datetime as dt
import pathlib
import re
import stat

import pytest

from wattfish.config import AppConfig, ConfigStore
from wattfish.core.commands import (
    ClimateCommand,
    LockCommand,
    SeatHeatingCommand,
    command_from_dict,
)
from wattfish.core.models import Seat, VehicleStatus
from wattfish.core.schedule import Schedule, ScheduleStore
from wattfish.providers import create, describe_all
from wattfish.providers.fake.provider import FakeProvider

PKG = pathlib.Path(__file__).resolve().parents[1] / "wattfish"


def test_saic_library_only_imported_by_saic_provider():
    """Only the SAIC provider may depend on the SAIC library."""
    offenders = [
        p.relative_to(PKG)
        for p in PKG.rglob("*.py")
        if re.search(r"^\s*(from|import)\s+saic_ismart_client_ng", p.read_text(), re.M)
        and "providers/saic" not in p.as_posix()
    ]
    assert offenders == []


@pytest.mark.parametrize(
    "command",
    [
        LockCommand(),
        ClimateCommand(on=True, temperature_c=21, fan_level=3),
        SeatHeatingCommand(seat=Seat.REAR_LEFT, level=1),
    ],
)
def test_command_roundtrip(command):
    """Commands survive serialisation.

    Args:
        command: Command to serialise and restore.
    """
    assert command_from_dict(command.to_dict()) == command


def test_unknown_command():
    """An unknown command type is refused."""
    with pytest.raises(ValueError):
        command_from_dict({"type": "self_destruct"})


def test_commands_run_on_provider():
    """Commands change the state of the demo vehicle."""
    provider = FakeProvider({"username": "x"})
    provider.delay = 0
    asyncio.run(command_from_dict({"type": "unlock"}).run(provider, "V"))
    asyncio.run(SeatHeatingCommand(seat="front_right", level=2).run(provider, "V"))
    assert provider.status.locked is False
    assert provider.status.seat_heating["front_right"] == 2


def test_status_merge_keeps_known_values():
    """Merging overrides only known values, maps per entry."""
    a = VehicleStatus(soc=50, locked=True, doors_open={"front_left": False})
    b = VehicleStatus(soc=60, doors_open={"rear_left": True})
    merged = a.merged_with(b)
    assert merged.soc == 60 and merged.locked is True
    assert merged.doors_open == {"front_left": False, "rear_left": True}


def test_schedule_roundtrip_and_next_run(tmp_path):
    """Timers survive storage (mode 0600) and find the next weekday."""
    s = Schedule(vehicle_id="V", time="07:15", weekdays=(0, 1, 2, 3, 4),
                 commands=[ClimateCommand(on=True, temperature_c=22)])
    store = ScheduleStore(tmp_path / "s.json")
    store.upsert(s)
    loaded = store.get(s.id)
    assert loaded == s
    saturday = dt.datetime(2026, 12, 5, 8, 0)
    assert loaded.next_run(saturday) == dt.datetime(2026, 12, 7, 7, 15)
    assert stat.S_IMODE((tmp_path / "s.json").stat().st_mode) == 0o600


def test_config_is_private(tmp_path):
    """The configuration has mode 0600 and can be deleted."""
    store = ConfigStore(tmp_path / "cfg")
    store.save(AppConfig(provider="demo", settings={"password": "secret"}, vehicle_id="V"))
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    assert store.load().settings["password"] == "secret"
    store.clear()
    assert not store.load().is_complete


def test_registry_lists_login_fields():
    """The registry describes all providers and creates them."""
    ids = {p["id"]: p for p in describe_all()}
    assert {"saic", "demo"} <= ids.keys()
    assert [f["key"] for f in ids["saic"]["fields"]] == ["username", "password", "region"]
    assert isinstance(create("demo", {"username": "x"}), FakeProvider)


def test_licenses_cover_all_bundled_packages():
    """Every bundled package has a license id and text."""
    from wattfish.licenses import all_licenses

    items = {i["name"].lower(): i for i in all_licenses()}
    expected = {"wattfish", "saic-python-client-ng", "httpx", "httpcore", "h11", "anyio",
                "idna", "certifi", "typing_extensions", "tenacity", "dacite"}
    assert expected <= items.keys()
    for name in expected:
        assert items[name]["license"] not in ("", "unknown"), name
        assert len(items[name]["text"]) > 100, name
    assert items["wattfish"]["license"] == "MIT"
    assert items["certifi"]["license"] == "MPL-2.0"
    assert items["openstreetmap"]["license"] == "ODbL-1.0"     # map data, not bundled
    assert "© OpenStreetMap contributors" in items["openstreetmap"]["text"]


def test_own_license_is_read_from_the_app_folder():
    """The sandboxed app can only read its own folder, so the spec installs LICENSE there."""
    from wattfish import licenses

    root = PKG.parents[1]      # source tree, /usr/share/wattfish on the device
    assert licenses._OWN_LICENSE == root / "LICENSE"
    assert "MIT License" in licenses.own()["text"]
    spec = (root / "rpm" / "wattfish.spec").read_text(encoding="utf-8")
    assert re.search(
        r'^install -Dm644 "\$SRC"/LICENSE %\{buildroot\}%\{_datadir\}/%\{name\}/LICENSE$',
        spec, re.M)


@pytest.mark.parametrize(
    ("command", "status", "expected"),
    [
        (LockCommand(), VehicleStatus(locked=True), True),
        (LockCommand(), VehicleStatus(locked=False), False),
        (LockCommand(), VehicleStatus(), None),
        (ClimateCommand(on=False), VehicleStatus(climate_on=False), True),
        (ClimateCommand(on=True), VehicleStatus(climate_on=False), False),
        (SeatHeatingCommand(seat=Seat.FRONT_LEFT, level=2), VehicleStatus(seat_heating={"front_left": 2}), True),
        (SeatHeatingCommand(seat=Seat.FRONT_LEFT, level=2), VehicleStatus(seat_heating={"front_left": 1}), False),
        (SeatHeatingCommand(seat=Seat.REAR_LEFT, level=1), VehicleStatus(seat_heating={"rear_left": 3}), True),
        (SeatHeatingCommand(seat=Seat.FRONT_RIGHT, level=0), VehicleStatus(seat_heating={}), None),
        (command_from_dict({"type": "steering_wheel_heating", "on": True}),
         VehicleStatus(steering_wheel_heating=True), True),
        (command_from_dict({"type": "rear_window_heating", "on": False}),
         VehicleStatus(rear_window_heating=True), False),
        (command_from_dict({"type": "unlock"}), VehicleStatus(locked=False), True),
        (command_from_dict({"type": "tailgate"}), VehicleStatus(tailgate_open=True), None),
        (LockCommand(), None, None),
    ],
)
def test_command_confirmed_by_status(command, status, expected):
    """A status confirms, refutes or does not tell the effect of a command.

    Args:
        command: Command that was sent.
        status: Status after the command.
        expected: Expected result of ``confirmed_by``.
    """
    assert command.confirmed_by(status) is expected


def test_map_user_agent_is_a_literal():
    """A bound value reaches the map plugin empty and OpenStreetMap blocks it."""
    qml = pathlib.Path(__file__).resolve().parents[2] / "qml" / "pages" / "VehicleMap.qml"
    assert re.search(r'name: "useragent"\s+value: "Wattfish[^"]*"\s+}', qml.read_text(encoding="utf-8"))
