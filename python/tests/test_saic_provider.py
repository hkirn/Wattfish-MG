"""SAIC mapping tests with a mocked library client (no network)."""

import asyncio
from types import SimpleNamespace
from unittest import mock

import httpx
import pytest

pytest.importorskip("Crypto")  # pycryptodome is compiled in the RPM build

from saic_ismart_client_ng.api.vehicle.climate.schema import HeatedSeat  # noqa: E402
from saic_ismart_client_ng.api.vehicle.schema import BasicVehicleStatus  # noqa: E402
from saic_ismart_client_ng.exceptions import SaicApiException, SaicLogoutException  # noqa: E402

from wattfish.core.errors import AuthError, ProviderError, VehicleUnreachableError  # noqa: E402
from wattfish.core.models import ClimateRequest, Seat  # noqa: E402
from wattfish.providers.saic import provider as saic  # noqa: E402


@pytest.mark.parametrize(
    ("series", "celsius", "idx"),
    [("EH32 S", 22, 8), ("EH32", 17, 3), ("EH32", 40, 17), ("ZS11", 16, 2), ("ZS11", 22, 8)],
)
def test_temperature_idx(series, celsius, idx):
    """Temperatures are limited and converted per model series.

    Args:
        series: Model series.
        celsius: Requested temperature in °C.
        idx: Expected API index.
    """
    assert saic.temperature_to_idx(series, celsius) == idx


def test_basic_status_mapping():
    """The SAIC status is converted, invalid values are dropped."""
    basic = BasicVehicleStatus(
        lockStatus=1, driverDoor=0, passengerDoor=1, bootStatus=0, interiorTemperature=87,
        exteriorTemperature=5, mileage=123456, fuelRangeElec=3125, extendedData1=81,
        remoteClimateStatus=2, frontLeftSeatHeatLevel=2,
    )
    s = saic.status_from_basic(basic)
    assert s.locked is True and s.tailgate_open is False
    assert s.doors_open == {"front_left": False, "front_right": True}
    assert s.interior_temp is None and s.exterior_temp == 5.0  # 87 = invalid marker
    assert s.odometer_km == 12345.6 and s.range_km == 312.5 and s.soc == 81
    assert s.climate_on is True and s.seat_heating == {"front_left": 2}


@pytest.fixture
def provider():
    """SAIC provider with one MG4 ("VIN1") and a mocked library client."""
    p = saic.SaicProvider({"username": "a@b.c", "password": "x", "region": "mg_eu"})
    api = mock.MagicMock()
    api.is_logged_in = True
    for name in ("login", "vehicle_list", "start_ac", "stop_ac", "control_climate",
                 "control_heated_seat", "lock_vehicle", "close"):
        # replies without a vehicle status unless a test sets one
        setattr(api, name, mock.AsyncMock(return_value=SimpleNamespace(basicVehicleStatus=None)))
    api.vehicle_list.return_value = SimpleNamespace(vinList=[
        SimpleNamespace(vin="VIN1", name=None, modelName="MG4", brandName="MG", series="EH32 S",
                        vehicleModelConfiguration=[]),
    ])
    p._api = api
    return p


def test_climate_uses_series_temperature(provider):
    """Starting the climate sends the index of the series, stopping stops it."""
    asyncio.run(provider.set_climate("VIN1", ClimateRequest(on=True, temperature_c=21)))
    provider._api.start_ac.assert_awaited_once_with("VIN1", temperature_idx=7)
    asyncio.run(provider.set_climate("VIN1", ClimateRequest(on=False)))
    provider._api.stop_ac.assert_awaited_once()


def test_rear_seat_is_on_off(provider):
    """Any level of a rear seat is sent as "on"."""
    asyncio.run(provider.set_seat_heating("VIN1", Seat.REAR_RIGHT, 1))
    provider._api.control_heated_seat.assert_awaited_once_with(
        "VIN1", seat=HeatedSeat.REAR_RIGHT, level=saic.REAR_HEATED_SEAT_ON_LEVEL
    )


def test_relogin_once_on_logout(provider):
    """An expired session leads to one new login and a second try."""
    provider._api.lock_vehicle.side_effect = [SaicLogoutException("expired", 401), None]
    asyncio.run(provider.lock("VIN1"))
    assert provider._api.lock_vehicle.await_count == 2


def test_error_mapping(provider):
    """Library exceptions become brand-neutral errors."""
    provider._api.lock_vehicle.side_effect = SaicApiException("asleep", return_code=4)
    with pytest.raises(VehicleUnreachableError):
        asyncio.run(provider.lock("VIN1"))
    provider._api.lock_vehicle.side_effect = SaicLogoutException("expired", 401)
    with pytest.raises(AuthError):
        asyncio.run(provider.lock("VIN1"))


def _set_heated_seat_config(provider, value):
    """Give the test car a seat heating entry in its model configuration.

    Args:
        provider: Provider of the fixture, changed in place.
        value: Value of the item "HeatedSeat", None = no value.
    """
    item = SimpleNamespace(itemCode="HeatedSeat", itemValue=value)
    info = provider._api.vehicle_list.return_value.vinList[0]
    info.vehicleModelConfiguration = [item]
    asyncio.run(provider.list_vehicles())


def _cached_status(provider, **levels):
    """Read a cached status with the given seat levels.

    Args:
        provider: Provider of the fixture.
        levels: Further fields of ``BasicVehicleStatus`` by name.

    Returns:
        The converted status.
    """
    provider._api.get_vehicle_status_cached = mock.AsyncMock(return_value=SimpleNamespace(
        basicVehicleStatus=BasicVehicleStatus(lockStatus=1, **levels),
        statusTime=1, gpsPosition=None,
    ))
    return asyncio.run(provider.get_status("VIN1", fresh=False))


@pytest.mark.parametrize(("value", "offered"), [("1", True), ("2", True), (None, True), ("", True), ("0", False)])
def test_seat_heating_from_model_configuration(provider, value, offered):
    """Seat heating is hidden only if the configuration says "0".

    Args:
        provider: Fixture.
        value: Configuration value.
        offered: Whether front seat heating is expected.
    """
    from wattfish.core.models import Feature

    _set_heated_seat_config(provider, value)
    assert (Feature.SEAT_HEATING_FRONT in provider.capabilities("VIN1")) is offered
    assert Feature.SEAT_HEATING_REAR not in provider.capabilities("VIN1")


def test_seat_heating_proven_by_status(provider):
    """Configuration says no seat heating, but the car reports seat levels."""
    from wattfish.core.models import Feature

    _set_heated_seat_config(provider, "0")
    assert Feature.SEAT_HEATING_FRONT not in provider.capabilities("VIN1")
    _cached_status(provider, frontLeftSeatHeatLevel=0, frontRightSeatHeatLevel=0)
    features = provider.capabilities("VIN1")
    assert Feature.SEAT_HEATING_FRONT in features
    assert Feature.SEAT_HEATING_REAR not in features
    _cached_status(provider, secondRowLeftSeatHeatLevel=0)   # rear seats reported too
    assert Feature.SEAT_HEATING_REAR in provider.capabilities("VIN1")


def _charging(**mgmt):
    """Convert charging data.

    Args:
        mgmt: Raw fields of ``ChrgMgmtData`` by name.

    Returns:
        The converted status.
    """
    from saic_ismart_client_ng.api.vehicle_charging.schema import ChrgMgmtData, ChrgMgmtDataResp

    return saic.status_from_charging(ChrgMgmtDataResp(chrgMgmtData=ChrgMgmtData(**mgmt)))


def test_charging_power_while_charging():
    """Power is battery current x voltage, shown as positive value."""
    # current = raw * 0.05 - 1000 -> -20 A (charging), voltage = raw * 0.25 -> 370 V
    s = _charging(bmsChrgSts=1, bmsPackCrnt=19600, bmsPackVol=1480)
    assert s.charging is True and s.charging_power_kw == 7.4


def test_charging_power_cleared_when_not_charging():
    """Without charging the power is 0.0, also in a merged status."""
    s = _charging(bmsChrgSts=0, bmsPackCrnt=19600, bmsPackVol=1480)
    assert s.charging is False and s.charging_power_kw == 0.0
    # merged onto an older status the old power must not survive
    from wattfish.core.models import VehicleStatus
    merged = VehicleStatus(charging=True, charging_power_kw=11.0).merged_with(s)
    assert merged.charging is False and merged.charging_power_kw == 0.0


def test_charging_power_unknown_or_implausible():
    """Missing or impossible values give no power."""
    assert _charging(bmsChrgSts=1).charging_power_kw is None
    assert _charging(bmsChrgSts=1, bmsPackCrnt=0, bmsPackVol=4000).charging_power_kw is None


@pytest.mark.parametrize(
    ("return_code", "message", "expected"),
    [
        (8, "Too frequent operations. Please use the physical key to restart the vehicle, "
            "lock the car and turn off the engine, and then try again.(71)", "rate_limited"),
        (8, "Vehicle is not locked", "rejected"),
        (4, "The remote control instruction failed, please try again later.", "unreachable"),
    ],
)
def test_error_mapping_rate_limit(provider, return_code, message, expected):
    """Rejections are told apart by code and message, the text is kept.

    Args:
        provider: Fixture.
        return_code: Return code of the server.
        message: Message of the server.
        expected: Expected neutral error code.
    """
    provider._api.lock_vehicle.side_effect = SaicApiException(message, return_code=return_code)
    with pytest.raises(Exception) as exc:
        asyncio.run(provider.lock("VIN1"))
    assert exc.value.code == expected
    assert str(exc.value) == message                     # server text kept for the UI


def test_command_returns_status_from_reply(provider):
    """The status in a command's reply is returned with the current time."""
    from saic_ismart_client_ng.api.vehicle.schema import VehicleControlResp

    provider._api.lock_vehicle.return_value = VehicleControlResp(
        basicVehicleStatus=BasicVehicleStatus(lockStatus=1, powerMode=0, remoteClimateStatus=0),
        failureType=0, rvcReqSts="Ag==",
    )
    status = asyncio.run(provider.lock("VIN1"))
    assert status.locked is True and status.powered_on is False and status.climate_on is False
    assert status.timestamp is not None


def test_reply_without_status_returns_none(provider):
    """A reply without status gives None."""
    assert asyncio.run(provider.lock("VIN1")) is None


@pytest.mark.parametrize(("power_mode", "expected"), [(0, False), (2, True), (None, None)])
def test_power_mode(power_mode, expected):
    """``powerMode`` tells whether the car is switched on.

    Args:
        power_mode: Raw value.
        expected: Expected ``powered_on``.
    """
    assert saic.status_from_basic(BasicVehicleStatus(powerMode=power_mode)).powered_on is expected


def test_error_mapping_vehicle_on(provider):
    """"Vehicle is powered on" becomes ``vehicle_on``."""
    provider._api.lock_vehicle.side_effect = SaicApiException(
        "Vehicle is powered on. Please turn it off and try again.(1)", return_code=8)
    with pytest.raises(Exception) as exc:
        asyncio.run(provider.lock("VIN1"))
    assert exc.value.code == "vehicle_on"



@pytest.mark.parametrize("region", ["mg_eu", "maxus_eu"])
def test_read_timeout_is_raised(region, monkeypatch):
    """The library gets the longer read timeout in every region.

    Args:
        region: Region of the login form.
        monkeypatch: Fixture.
    """
    captured = {}

    class FakeSaicApi:
        def __init__(self, configuration):
            """Keep the configuration for the check."""
            captured["config"] = configuration

    monkeypatch.setattr(saic, "SaicApi", FakeSaicApi)
    saic.SaicProvider({"username": "a@b.c", "password": "x", "region": region})
    assert captured["config"].read_timeout == saic.READ_TIMEOUT == 15.0


def _position(status=2, time=1700000000, satellites=8, latitude=52516270, longitude=13377700):
    """Convert a raw GPS position of the library.

    Args:
        status: ``gpsStatus``, 0/1 = no fix, 2/3 = fix.
        time: Epoch seconds.
        satellites: Number of satellites.
        latitude: 1e-6 degrees, None as in the server's cached status.
        longitude: Like ``latitude``.

    Returns:
        The vehicle status with the position.
    """
    from saic_ismart_client_ng.api.schema import GpsPosition
    from wattfish.core.models import VehicleStatus

    point = GpsPosition.WayPoint
    result = VehicleStatus()
    saic._gps(result, GpsPosition(gpsStatus=status, timeStamp=time, wayPoint=point(
        position=point.Position(latitude=latitude, longitude=longitude), satellites=satellites)))
    return result


def test_position_with_time_and_reception():
    """Coordinates are converted to degrees, time and reception are kept."""
    s = _position()
    assert (s.latitude, s.longitude) == (52.51627, 13.3777)
    assert s.position_timestamp == 1700000000
    assert s.gps_fix is True and s.gps_satellites == 8
    assert _position(status=0).gps_fix is False
    assert _position(status=None, time=None).position_timestamp is None


def test_position_missing_or_invalid():
    """The cached status has an empty position; impossible values are dropped."""
    from wattfish.core.models import VehicleStatus

    empty = VehicleStatus()
    assert _position(None, None, None, None, None) == empty
    assert _position(latitude=0, longitude=0) == empty
    assert _position(latitude=91_000_000) == empty
    saic._gps(empty, None)
    assert not empty.has_position


def _caused(exc, cause):
    """Give an exception a cause, as the library does with "raise ... from".

    Args:
        exc: Exception of the library.
        cause: Original exception.

    Returns:
        ``exc``.
    """
    exc.__cause__ = cause
    return exc


@pytest.mark.parametrize("exc, code", [
    (_caused(SaicApiException("failed", 500), httpx.ConnectError("offline")), "no_connection"),
    (_caused(SaicApiException("failed", 500), httpx.ConnectTimeout("slow")), "no_connection"),
    (_caused(SaicApiException("failed", 500), httpx.ReadTimeout("slow")), "provider_error"),
    (_caused(SaicApiException("<html>", 502), ValueError("no JSON")), "provider_error"),
    (SaicApiException("service unavailable", 6), "provider_error"),
    (SaicApiException("wrong password", 5), "auth"),
    (SaicLogoutException("wrong password", 401), "auth"),
])
def test_login_errors(provider, exc, code):
    """Only a refusal by the server counts as wrong credentials, tried once.

    Args:
        provider: Fixture.
        exc: Exception of the library's login.
        code: Expected error code.
    """
    provider._api.is_logged_in = False
    provider._api.login.side_effect = exc
    with pytest.raises(ProviderError) as info:
        asyncio.run(provider.lock("VIN1"))
    assert info.value.code == code
    assert provider._api.login.await_count == 1


@pytest.mark.parametrize(("status", "minutes", "invalid", "expected"), [
    (10, 101, 0, 101),
    (10, 1023, 1, 0),      # placeholder of the car
    (10, 34, 1, 0),        # marked as invalid
    (10, None, None, 0),
    (0, 34, 0, 0),         # not charging
])
def test_charging_minutes_left(status, minutes, invalid, expected):
    """The remaining time is 0 unless the car charges and reports a valid one."""
    s = _charging(bmsChrgSts=status, chrgngRmnngTime=minutes, chrgngRmnngTimeV=invalid)
    assert s.charging_minutes_left == expected


def test_charging_minutes_do_not_survive_merging():
    """An old remaining time disappears if the new status has no valid one."""
    from wattfish.core.models import VehicleStatus

    new = _charging(bmsChrgSts=10, chrgngRmnngTime=1023, chrgngRmnngTimeV=1)
    assert VehicleStatus(charging_minutes_left=50).merged_with(new).charging_minutes_left == 0


@pytest.mark.parametrize(("code", "amps"), [(1, 6), (2, 8), (3, 16), (4, 0), (0, None), (None, None), (9, None)])
def test_charge_current_limit(code, amps):
    """The code of the car is converted to A; 0 A = no limit, None = unknown."""
    assert _charging(bmsAltngChrgCrntDspCmd=code).charge_current_limit == amps


def test_charging_commands_use_the_right_requests(provider):
    """Start and stop reach the library."""
    provider._api.control_charging = mock.AsyncMock()
    assert asyncio.run(provider.set_charging("VIN1", True)) is None
    provider._api.control_charging.assert_awaited_with("VIN1", stop_charging=False)
    asyncio.run(provider.set_charging("VIN1", False))
    provider._api.control_charging.assert_awaited_with("VIN1", stop_charging=True)


def test_charging_requests_match_the_library():
    """The real library turns the call into the expected request body."""
    from saic_ismart_client_ng import SaicApi
    from saic_ismart_client_ng.model import SaicApiConfiguration

    async def run():
        """Record the request instead of sending it."""
        p = saic.SaicProvider({"username": "a@b.c", "password": "x"})
        api = SaicApi(SaicApiConfiguration.mg_eu("a@b.c", "x"))
        sent = mock.AsyncMock()
        with mock.patch.object(SaicApi, "execute_api_call_with_event_id", sent), \
                mock.patch.object(SaicApi, "is_logged_in", True):
            p._api = api
            await p.set_charging("VIN1", True)
        return sent.await_args.args[1], sent.await_args.kwargs["body"]

    path, start = asyncio.run(run())
    assert path == "/vehicle/charging/control" and start.chrgCtrlReq == 1
    assert start.tboxEleccLckCtrlReq == 0 and start.tboxV2XReq == 0


def test_tyre_pressures():
    """Raw values as seen on the user's car become bar."""
    s = saic.status_from_basic(BasicVehicleStatus(
        frontLeftTyrePressure=68, frontRightTyrePressure=70,
        rearLeftTyrePressure=67, rearRightTyrePressure=66))
    assert s.tyre_pressures == {
        "front_left": 2.72, "front_right": 2.8, "rear_left": 2.68, "rear_right": 2.64}


@pytest.mark.parametrize("raw", [None, 0, -128, 255])
def test_invalid_tyre_pressure_is_dropped(raw):
    """Placeholders are left out and do not replace a known value."""
    from wattfish.core.models import VehicleStatus

    s = saic.status_from_basic(BasicVehicleStatus(frontLeftTyrePressure=raw, rearLeftTyrePressure=67))
    assert s.tyre_pressures == {"rear_left": 2.68}
    merged = VehicleStatus(tyre_pressures={"front_left": 2.7, "rear_left": 2.5}).merged_with(s)
    assert merged.tyre_pressures == {"front_left": 2.7, "rear_left": 2.68}
