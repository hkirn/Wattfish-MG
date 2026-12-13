import asyncio
import stat

import pytest

from wattfish import apilog
from wattfish.backend import Backend
from wattfish.config import ConfigStore

FAKE_VIN = "LSJTEST0000000001"


@pytest.fixture
def logdir(tmp_path, monkeypatch):
    """Directory of the log for one test; logging is switched off afterwards."""
    monkeypatch.setenv("WATTFISH_DATA_DIR", str(tmp_path / "data"))
    yield tmp_path / "data"
    apilog.configure(False)


def test_redact_removes_personal_data():
    """Secrets, account, VIN, e-mail and position are removed, the rest stays."""
    data = {
        "access_token": "abc", "refresh_token": "def", "account": "me@example.com",
        "user_name": "me", "vin": FAKE_VIN, "note": f"car {FAKE_VIN} of me@example.com",
        "gpsPosition": {"wayPoint": {"position": {"latitude": 49123456, "longitude": 9123456,
                                                   "altitude": 200}}},
        "failureType": 0, "name": "MG4 Electric",
    }
    out = apilog.redact(data)
    assert out["access_token"] == out["refresh_token"] == "***"
    assert out["account"] == out["user_name"] == "<user>"
    assert out["vin"] == "LSJ…001"
    assert out["note"] == "car LSJ…001 of <e-mail>"
    pos = out["gpsPosition"]["wayPoint"]["position"]
    assert pos["latitude"] == pos["longitude"] == "<removed>" and pos["altitude"] == 200
    assert out["failureType"] == 0 and out["name"] == "MG4 Electric"


def test_logged_api_writes_calls_results_and_errors(logdir):
    """Calls, results and exceptions of the library end up redacted in the log."""
    pytest.importorskip("Crypto")
    from saic_ismart_client_ng.api.vehicle.schema import VehicleControlResp
    from saic_ismart_client_ng.exceptions import SaicApiException

    from wattfish.providers.saic.provider import _LoggedApi

    class FakeApi:
        is_logged_in = True

        async def unlock_vehicle(self, vin):
            """Stand-in that succeeds."""
            return VehicleControlResp(failureType=0, rvcReqSts="AQ==")

        async def lock_vehicle(self, vin):
            """Stand-in that fails with the VIN in the message."""
            raise SaicApiException(f"vehicle {vin} not reachable", return_code=4)

    apilog.configure(True)
    api = _LoggedApi(FakeApi())
    assert api.is_logged_in is True                       # plain attributes pass through
    asyncio.run(api.unlock_vehicle(FAKE_VIN))
    with pytest.raises(SaicApiException):
        asyncio.run(api.lock_vehicle(FAKE_VIN))
    apilog.configure(False)

    text = (logdir / "wattfish.log").read_text()
    assert 'saic → unlock_vehicle("LSJ…001")' in text
    assert "saic ← unlock_vehicle:" in text and '"failureType":0' in text and '"rvcReqSts":"AQ=="' in text
    assert "saic ✗ lock_vehicle: SaicApiException" in text and '"return_code":4' in text
    assert FAKE_VIN not in text and "LSJ…001" in text
    assert stat.S_IMODE((logdir / "wattfish.log").stat().st_mode) == 0o600


def test_disabled_log_writes_nothing(logdir):
    """No file is created while the log is off."""
    apilog.call("saic", "x", (), {})
    assert not (logdir / "wattfish.log").exists()


def test_backend_toggle_is_persisted(tmp_path, logdir):
    """The backend switches the log and stores the setting."""
    store = ConfigStore(tmp_path / "cfg")
    b = Backend(store=store, sender=lambda *a: None)
    try:
        assert b.api_log_status()["enabled"] is False
        status = b.set_api_log(True)
        assert status["enabled"] is True and status["path"].endswith("wattfish.log")
        assert store.load_preferences() == {"api_log": True}
        apilog.call("saic", "login", (), {})
        assert b.api_log_status()["size"] > 0
        assert b.clear_api_log()["enabled"] is True        # clearing keeps it on
        assert b.set_api_log(False)["enabled"] is False
    finally:
        b.shutdown()
    store.clear()                                           # logout keeps preferences
    assert store.load_preferences() == {"api_log": False}


def test_cli_log_command(tmp_path, logdir, monkeypatch, capsys):
    """``wattfish-cli log`` switches the log and prints its state."""
    from wattfish import cli

    monkeypatch.setenv("WATTFISH_CONFIG_DIR", str(tmp_path / "cfg"))
    assert cli.main(["log", "on"]) == 0
    assert "API log: on" in capsys.readouterr().out
    assert cli.main(["log", "status"]) == 0
    assert "wattfish.log" in capsys.readouterr().out
    assert cli.main(["log", "off"]) == 0
    assert "API log: off" in capsys.readouterr().out


def test_error_logs_cause_chain(logdir):
    """The library's generic 'failed unexpectedly' (500) hides the real cause."""
    pytest.importorskip("Crypto")
    from saic_ismart_client_ng.exceptions import SaicApiException

    def parse_response():
        """Raise the original error."""
        raise KeyError(f"rvcReqSts missing for {FAKE_VIN}")

    def deserialize():
        """Wrap the original error like the library does."""
        try:
            parse_response()
        except KeyError as exc:
            raise ValueError("cannot build VehicleControlResp") from exc

    apilog.configure(True)
    try:
        try:
            deserialize()
        except ValueError as exc:
            raise SaicApiException("API call POST /vehicle/control failed unexpectedly",
                                   return_code=500) from exc
    except SaicApiException as exc:
        apilog.error("saic", "stop_ac", exc)
    apilog.configure(False)

    lines = (logdir / "wattfish.log").read_text().splitlines()
    text = "\n".join(lines)
    assert "saic ✗ stop_ac: SaicApiException" in text and '"return_code":500' in text
    assert "caused by ValueError: cannot build VehicleControlResp at test_apilog.py:" in text
    assert "in deserialize" in text
    assert "caused by KeyError: 'rvcReqSts missing for LSJ…001' at test_apilog.py:" in text
    assert "in parse_response" in text
    assert FAKE_VIN not in text
