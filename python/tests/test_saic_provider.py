"""SAIC mapping tests with a mocked library client (no network)."""

import asyncio
from types import SimpleNamespace
from unittest import mock

import pytest

pytest.importorskip("Crypto")  # pycryptodome is compiled in the RPM build

from saic_ismart_client_ng.api.vehicle.climate.schema import HeatedSeat  # noqa: E402
from saic_ismart_client_ng.api.vehicle.schema import BasicVehicleStatus  # noqa: E402
from saic_ismart_client_ng.exceptions import SaicApiException, SaicLogoutException  # noqa: E402

from wattfish.core.errors import AuthError, VehicleUnreachableError  # noqa: E402
from wattfish.core.models import ClimateRequest, Seat  # noqa: E402
from wattfish.providers.saic import provider as saic  # noqa: E402


@pytest.mark.parametrize(
    ("series", "celsius", "idx"),
    [("EH32 S", 22, 8), ("EH32", 17, 3), ("EH32", 40, 17), ("ZS11", 16, 2), ("ZS11", 22, 8)],
)
def test_temperature_idx(series, celsius, idx):
    assert saic.temperature_to_idx(series, celsius) == idx


def test_basic_status_mapping():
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
    p = saic.SaicProvider({"username": "a@b.c", "password": "x", "region": "mg_eu"})
    api = mock.MagicMock()
    api.is_logged_in = True
    for name in ("login", "vehicle_list", "start_ac", "stop_ac", "control_climate",
                 "control_heated_seat", "lock_vehicle", "close"):
        setattr(api, name, mock.AsyncMock())
    api.vehicle_list.return_value = SimpleNamespace(vinList=[
        SimpleNamespace(vin="VIN1", name=None, modelName="MG4", brandName="MG", series="EH32 S",
                        vehicleModelConfiguration=[]),
    ])
    p._api = api
    return p


def test_climate_uses_series_temperature(provider):
    asyncio.run(provider.set_climate("VIN1", ClimateRequest(on=True, temperature_c=21)))
    provider._api.start_ac.assert_awaited_once_with("VIN1", temperature_idx=7)
    asyncio.run(provider.set_climate("VIN1", ClimateRequest(on=False)))
    provider._api.stop_ac.assert_awaited_once()


def test_rear_seat_is_on_off(provider):
    asyncio.run(provider.set_seat_heating("VIN1", Seat.REAR_RIGHT, 1))
    provider._api.control_heated_seat.assert_awaited_once_with(
        "VIN1", seat=HeatedSeat.REAR_RIGHT, level=saic.REAR_HEATED_SEAT_ON_LEVEL
    )


def test_relogin_once_on_logout(provider):
    provider._api.lock_vehicle.side_effect = [SaicLogoutException("expired", 401), None]
    asyncio.run(provider.lock("VIN1"))
    assert provider._api.lock_vehicle.await_count == 2


def test_error_mapping(provider):
    provider._api.lock_vehicle.side_effect = SaicApiException("asleep", return_code=4)
    with pytest.raises(VehicleUnreachableError):
        asyncio.run(provider.lock("VIN1"))
    provider._api.lock_vehicle.side_effect = SaicLogoutException("expired", 401)
    with pytest.raises(AuthError):
        asyncio.run(provider.lock("VIN1"))
