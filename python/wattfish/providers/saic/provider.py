"""Provider for SAIC vehicles (MG, Maxus) via ``saic_ismart_client_ng``.

This is the ONLY module of the app that may import the SAIC library.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from typing import TYPE_CHECKING, Any, TypeVar

from saic_ismart_client_ng import SaicApi
from saic_ismart_client_ng.api.vehicle.schema import BasicVehicleStatus
from saic_ismart_client_ng.api.vehicle.climate.schema import (
    REAR_HEATED_SEAT_ON_LEVEL,
    HeatedSeat,
)
from saic_ismart_client_ng.exceptions import SaicApiException, SaicLogoutException
from saic_ismart_client_ng.model import SaicApiConfiguration

from wattfish import apilog
from wattfish.core.errors import (
    AuthError,
    ProviderError,
    RateLimitedError,
    RequestRejectedError,
    VehicleOnError,
    VehicleUnreachableError,
)
from wattfish.core.models import (
    ClimateLimits,
    ClimateRequest,
    Feature,
    Seat,
    VehicleInfo,
    VehicleStatus,
)
from wattfish.core.provider import SettingField, VehicleProvider

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from saic_ismart_client_ng.api.vehicle.schema import VinInfo
    from saic_ismart_client_ng.api.vehicle_charging.schema import ChrgMgmtDataResp

LOG = logging.getLogger(__name__)
R = TypeVar("R")

# Seconds to wait for a reply. The library's default of 5 s is too short right
# after the car was woken up (seen: ReadTimeout on the charging data).
READ_TIMEOUT = 15.0

_REGIONS = {
    "mg_eu": SaicApiConfiguration.mg_eu,
    "mg_au": SaicApiConfiguration.mg_au,
    "mg_tr": SaicApiConfiguration.mg_tr,
    "mg_br": SaicApiConfiguration.mg_br,
    "maxus_eu": SaicApiConfiguration.maxus_eu,
}

_SEATS = {
    Seat.FRONT_LEFT: HeatedSeat.FRONT_LEFT,
    Seat.FRONT_RIGHT: HeatedSeat.FRONT_RIGHT,
    Seat.REAR_LEFT: HeatedSeat.REAR_LEFT,
    Seat.REAR_RIGHT: HeatedSeat.REAR_RIGHT,
}


# ---- value conversion helpers (pure functions, unit tested) -----------------
def climate_limits_for_series(series: str | None) -> ClimateLimits:
    """Temperature range per model series (same table as saic-python-mqtt-gateway)."""
    series = (series or "").upper()
    if series.startswith("EH32"):       # MG4 – verified on a real car: 21 °C -> idx 7 shows 21 °C
        return ClimateLimits(temp_min=17, temp_max=31, temp_default=22)
    if series.startswith("MZS3E"):
        return ClimateLimits(temp_min=16, temp_max=31, temp_default=22)
    return ClimateLimits(temp_min=16, temp_max=28, temp_default=22)


def temperature_to_idx(series: str | None, celsius: int) -> int:
    limits = climate_limits_for_series(series)
    celsius = max(limits.temp_min, min(limits.temp_max, int(celsius)))
    offset = 3 if (series or "").upper().startswith("EH32") else 2
    return offset + celsius - limits.temp_min


def _valid_temp(value: int | None) -> float | None:
    if value is None or not -127 <= value < 127 or value == 87:
        return None
    return float(value)


def _flag(value: int | None) -> bool | None:
    return None if value is None else value != 0


def _range_km(raw: int | None) -> float | None:
    if raw is None or not 1 <= raw < 20460:
        return None
    return raw / 10.0


def _soc(raw: float | None) -> float | None:
    if raw is None or not 0 <= raw <= 100:
        return None
    return float(raw)


def status_from_basic(basic: BasicVehicleStatus | None) -> VehicleStatus:
    if basic is None:
        return VehicleStatus()
    status = VehicleStatus(
        soc=_soc(basic.extendedData1) if basic.extendedData1 else None,
        range_km=_range_km(basic.fuelRangeElec),
        locked=_flag(basic.lockStatus),
        tailgate_open=_flag(basic.bootStatus),
        bonnet_open=_flag(basic.bonnetStatus),
        interior_temp=_valid_temp(basic.interiorTemperature),
        exterior_temp=_valid_temp(basic.exteriorTemperature),
        odometer_km=basic.mileage / 10.0 if basic.mileage and basic.mileage > 0 else None,
        battery_voltage=(
            basic.batteryVoltage / 10.0 if basic.batteryVoltage and basic.batteryVoltage > 0 else None
        ),
        steering_wheel_heating=_flag(basic.steeringHeatLevel),
        rear_window_heating=_flag(basic.rmtHtdRrWndSt),
    )
    if basic.remoteClimateStatus is not None:
        status.climate_on = basic.remoteClimateStatus > 0
    if basic.powerMode is not None:
        # 0 = off; 2 = on (seen while the car refused remote commands with
        # "Vehicle is powered on"); other values are treated as on as well
        status.powered_on = basic.powerMode > 0
    doors = {
        "front_left": basic.driverDoor,
        "front_right": basic.passengerDoor,
        "rear_left": basic.rearLeftDoor,
        "rear_right": basic.rearRightDoor,
    }
    status.doors_open = {k: v != 0 for k, v in doors.items() if v is not None}
    windows = {
        "front_left": basic.driverWindow,
        "front_right": basic.passengerWindow,
        "rear_left": basic.rearLeftWindow,
        "rear_right": basic.rearRightWindow,
    }
    status.windows_open = {k: v != 0 for k, v in windows.items() if v is not None}
    seats = {
        Seat.FRONT_LEFT.value: basic.frontLeftSeatHeatLevel,
        Seat.FRONT_RIGHT.value: basic.frontRightSeatHeatLevel,
        Seat.REAR_LEFT.value: basic.secondRowLeftSeatHeatLevel,
        Seat.REAR_RIGHT.value: basic.secondRowRightSeatHeatLevel,
    }
    status.seat_heating = {k: int(v) for k, v in seats.items() if v is not None}
    return status


def status_from_charging(resp: ChrgMgmtDataResp | None) -> VehicleStatus:
    status = VehicleStatus()
    if resp is None:
        return status
    if (mgmt := resp.chrgMgmtData) is not None:
        if mgmt.bmsPackSOCDsp is not None:
            status.soc = _soc(mgmt.bmsPackSOCDsp / 10.0)
        if mgmt.bmsChrgSts is not None:
            status.charging = mgmt.is_bms_charging
            status.charging_power_kw = _charging_power(mgmt) if status.charging else 0.0
    if (rvs := resp.rvsChargeStatus) is not None:
        status.range_km = _range_km(rvs.fuelRangeElec)
        if rvs.chargingGunState is not None:
            status.plugged_in = rvs.chargingGunState != 0
    return status


def _is_vehicle_on(message: str) -> bool:
    """SAIC's "Vehicle is powered on" rejection (return code 8, reason 1).

    Seen on an MG4 for lock and climate while the status reported powerMode 2.
    """
    return "(1)" in message or "powered on" in message.lower()


def _is_rate_limit(message: str) -> bool:
    """SAIC's "too frequent operations" rejection (return code 8, reason 71).

    Seen on an MG4 after three remote climate starts within ~30 minutes:
    "Too frequent operations. Please use the physical key to restart the
    vehicle, lock the car and turn off the engine, and then try again.(71)"
    """
    return "(71)" in message or "too frequent" in message.lower()


def _charging_power(mgmt: Any) -> float | None:
    """Charging power in kW from battery current x voltage (library helper).

    The battery current is negative while charging, so the magnitude is used.
    Implausible values (e.g. sensor defaults) are dropped.
    """
    power = mgmt.decoded_power
    if power is None:
        return None
    power = abs(power)
    return round(power, 1) if power < 400 else None


def _gps(status: VehicleStatus, gps: Any) -> None:
    pos = getattr(getattr(gps, "wayPoint", None), "position", None)
    if pos is not None and pos.latitude and pos.longitude:
        status.latitude = pos.latitude / 1_000_000
        status.longitude = pos.longitude / 1_000_000


class _LoggedApi:
    """Pass-through to ``SaicApi`` that writes every call into the library and
    what comes back (result or exception) to the optional API log
    (``wattfish.apilog``; filtered for personal data, off by default)."""

    def __init__(self, api: SaicApi) -> None:
        self._wrapped = api

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._wrapped, name)
        if not inspect.iscoroutinefunction(attr):
            return attr  # properties and plain methods (is_logged_in, logout …)

        async def logged(*args: Any, **kwargs: Any) -> Any:
            apilog.call("saic", name, args, kwargs)
            try:
                value = await attr(*args, **kwargs)
            except BaseException as exc:
                apilog.error("saic", name, exc)
                raise
            apilog.result("saic", name, value)
            return value

        return logged


# ---- provider ---------------------------------------------------------------
class SaicProvider(VehicleProvider):
    id = "saic"
    name = "MG / SAIC iSmart"

    def __init__(self, settings: dict[str, Any]) -> None:
        super().__init__(settings)
        region = settings.get("region", "mg_eu")
        factory = _REGIONS.get(region, SaicApiConfiguration.mg_eu)
        configuration = factory(
            settings["username"], settings["password"], read_timeout=READ_TIMEOUT
        )
        self._api = _LoggedApi(SaicApi(configuration))
        self._vehicles: dict[str, VinInfo] = {}
        # Seats for which the vehicle status reported a heating level: proof
        # that the car has seat heating, whatever its model configuration says
        self._seats_seen: dict[str, set[str]] = {}
        self._login_lock = asyncio.Lock()

    @classmethod
    def settings_schema(cls) -> list[SettingField]:
        return [
            SettingField("username", "E-mail address", kind="email"),
            SettingField("password", "Password", kind="password"),
            SettingField(
                "region",
                "Region",
                kind="choice",
                default="mg_eu",
                choices=[
                    {"value": "mg_eu", "label": "MG Europe"},
                    {"value": "mg_au", "label": "MG Australia / NZ"},
                    {"value": "mg_tr", "label": "MG Turkey"},
                    {"value": "mg_br", "label": "MG Brazil"},
                    {"value": "maxus_eu", "label": "Maxus Europe"},
                ],
            ),
        ]

    # ---- error handling ------------------------------------------------
    async def _call(self, func: Callable[[], Awaitable[R]]) -> R:
        """Run a library call, re-login once on session expiry, map errors."""
        for attempt in (1, 2):
            try:
                if not self._api.is_logged_in:
                    await self.login()
                return await func()
            except SaicLogoutException as exc:
                if attempt == 2:
                    raise AuthError(str(exc)) from exc
                LOG.info("SAIC session expired, logging in again")
            except SaicApiException as exc:
                raise self._map_error(exc) from exc
            except ValueError as exc:
                raise RequestRejectedError(str(exc)) from exc
            except Exception as exc:  # httpx / tenacity / network
                raise ProviderError(f"{type(exc).__name__}: {exc}") from exc
        raise AssertionError("unreachable")

    @staticmethod
    def _map_error(exc: SaicApiException) -> ProviderError:
        message = getattr(exc, "saic_message", None) or str(exc)
        if exc.is_logged_out:
            return AuthError(message)
        if exc.is_vehicle_unreachable:
            return VehicleUnreachableError(message)
        if exc.is_request_rejected and _is_rate_limit(message):
            return RateLimitedError(message)
        if exc.is_request_rejected and _is_vehicle_on(message):
            return VehicleOnError(message)
        if exc.is_request_rejected or exc.is_vehicle_not_locked:
            return RequestRejectedError(message)
        return ProviderError(message)

    # ---- session ------------------------------------------------------------
    async def login(self) -> None:
        async with self._login_lock:
            if self._api.is_logged_in:
                return
            try:
                await self._api.login()
            except SaicApiException as exc:
                mapped = self._map_error(exc)
                # an unspecific error during login almost always means bad credentials
                if type(mapped) is ProviderError:
                    mapped = AuthError(str(exc))
                raise mapped from exc
            except Exception as exc:
                raise ProviderError(f"{type(exc).__name__}: {exc}") from exc

    async def logout(self) -> None:
        try:
            self._api.logout()
        except Exception:  # noqa: BLE001 - best effort
            LOG.debug("logout failed", exc_info=True)

    async def close(self) -> None:
        await self._api.close()

    # ---- description ----------------------------------------------------
    def _series(self, vehicle_id: str) -> str | None:
        info = self._vehicles.get(vehicle_id)
        return info.series if info else None

    def _model_property(self, vehicle_id: str, code: str) -> str | None:
        """Value of an item of the vehicle's model configuration.

        None if the item is missing or has no value (= unknown).
        """
        info = self._vehicles.get(vehicle_id)
        for item in info.vehicleModelConfiguration if info else []:
            if (item.itemCode or "").strip().upper() == code.upper():
                value = (item.itemValue or "").strip()
                return value or None
        return None

    def capabilities(self, vehicle_id: str) -> set[Feature]:
        features = {
            Feature.STATUS,
            Feature.LOCK,
            Feature.UNLOCK,
            Feature.TAILGATE,
            Feature.CLIMATE,
            Feature.DEFROST,
            Feature.STEERING_WHEEL_HEATING,
            Feature.REAR_WINDOW_HEATING,
        }
        # Seat heating: the model configuration ("HeatedSeat": 1 = levels,
        # 2 = on/off, 0 = none) is not reliable (an MG4 with seat heating did
        # not report it), so a heating level in the vehicle status counts as
        # proof as well. Unknown configuration -> offered; the car rejects the
        # command if it has no seat heating.
        seen = self._seats_seen.get(vehicle_id, set())
        heated = self._model_property(vehicle_id, "HeatedSeat")
        if heated != "0" or seen & {Seat.FRONT_LEFT.value, Seat.FRONT_RIGHT.value}:
            features.add(Feature.SEAT_HEATING_FRONT)
        if seen & {Seat.REAR_LEFT.value, Seat.REAR_RIGHT.value}:
            features.add(Feature.SEAT_HEATING_REAR)
        return features

    def climate_limits(self, vehicle_id: str) -> ClimateLimits:
        limits = climate_limits_for_series(self._series(vehicle_id))
        if self._model_property(vehicle_id, "HeatedSeat") == "2":
            limits.seat_heat_levels_front = 1  # on/off seats
        return limits

    # ---- data ---------------------------------------------------------------
    async def list_vehicles(self) -> list[VehicleInfo]:
        resp = await self._call(self._api.vehicle_list)
        self._vehicles = {v.vin: v for v in resp.vinList if v.vin}
        return [
            VehicleInfo(
                id=v.vin,
                name=v.name or v.modelName or v.vin,
                model=v.modelName,
                brand=v.brandName,
            )
            for v in self._vehicles.values()
        ]

    async def _ensure_vehicles(self) -> None:
        if not self._vehicles:
            await self.list_vehicles()

    async def get_status(self, vehicle_id: str, *, fresh: bool) -> VehicleStatus:
        status = await self._read_status(vehicle_id, fresh=fresh)
        if status.seat_heating:
            self._seats_seen.setdefault(vehicle_id, set()).update(status.seat_heating)
        return status

    async def _read_status(self, vehicle_id: str, *, fresh: bool) -> VehicleStatus:
        await self._ensure_vehicles()
        if not fresh:
            cached = await self._call(lambda: self._api.get_vehicle_status_cached(vehicle_id))
            status = status_from_basic(cached.basicVehicleStatus)
            status.timestamp = cached.statusTime
            _gps(status, cached.gpsPosition)
            return status

        vehicle = await self._call(lambda: self._api.get_vehicle_status(vehicle_id))
        status = status_from_basic(vehicle.basicVehicleStatus)
        status.timestamp = vehicle.statusTime
        _gps(status, vehicle.gpsPosition)
        try:
            charging = await self._call(
                lambda: self._api.get_vehicle_charging_management_data(vehicle_id)
            )
        except AuthError:
            raise
        except ProviderError as exc:
            LOG.warning("charging data unavailable: %s", exc)
        else:
            status = status.merged_with(status_from_charging(charging))
        return status

    # ---- commands -------------------------------------------------------
    # Every control command of the library replies with VehicleControlResp,
    # which carries the vehicle status after the command. It is returned so
    # that the backend does not have to read the status again.
    def _status_from_reply(self, vehicle_id: str, resp: Any) -> VehicleStatus | None:
        basic = getattr(resp, "basicVehicleStatus", None)
        if not isinstance(basic, BasicVehicleStatus):
            return None
        status = status_from_basic(basic)
        status.timestamp = int(time.time())
        _gps(status, getattr(resp, "gpsPosition", None))
        if status.seat_heating:
            self._seats_seen.setdefault(vehicle_id, set()).update(status.seat_heating)
        return status

    async def _control(self, vehicle_id: str, func: Callable[[], Awaitable[Any]]) -> VehicleStatus | None:
        return self._status_from_reply(vehicle_id, await self._call(func))

    async def lock(self, vehicle_id: str) -> VehicleStatus | None:
        return await self._control(vehicle_id, lambda: self._api.lock_vehicle(vehicle_id))

    async def unlock(self, vehicle_id: str) -> VehicleStatus | None:
        return await self._control(vehicle_id, lambda: self._api.unlock_vehicle(vehicle_id))

    async def open_tailgate(self, vehicle_id: str) -> VehicleStatus | None:
        return await self._control(vehicle_id, lambda: self._api.open_tailgate(vehicle_id))

    async def set_climate(self, vehicle_id: str, request: ClimateRequest) -> VehicleStatus | None:
        await self._ensure_vehicles()
        if not request.on:
            return await self._control(vehicle_id, lambda: self._api.stop_ac(vehicle_id))
        limits = self.climate_limits(vehicle_id)
        celsius = request.temperature_c or limits.temp_default
        idx = temperature_to_idx(self._series(vehicle_id), celsius)
        if request.fan_level is None:
            return await self._control(
                vehicle_id, lambda: self._api.start_ac(vehicle_id, temperature_idx=idx)
            )
        fan = max(1, min(limits.fan_levels, request.fan_level))
        return await self._control(
            vehicle_id,
            lambda: self._api.control_climate(
                vehicle_id, fan_speed=fan, ac_on=True, temperature_idx=idx
            ),
        )

    async def defrost(self, vehicle_id: str) -> VehicleStatus | None:
        return await self._control(vehicle_id, lambda: self._api.start_front_defrost(vehicle_id))

    async def set_seat_heating(self, vehicle_id: str, seat: Seat, level: int) -> VehicleStatus | None:
        if seat.is_rear and level > 0:
            level = REAR_HEATED_SEAT_ON_LEVEL
        level = max(0, min(3, level))
        return await self._control(
            vehicle_id,
            lambda: self._api.control_heated_seat(vehicle_id, seat=_SEATS[seat], level=level),
        )

    async def set_steering_wheel_heating(self, vehicle_id: str, on: bool) -> VehicleStatus | None:
        return await self._control(
            vehicle_id, lambda: self._api.control_heated_steering_wheel(vehicle_id, enable=on)
        )

    async def set_rear_window_heating(self, vehicle_id: str, on: bool) -> VehicleStatus | None:
        return await self._control(
            vehicle_id, lambda: self._api.control_rear_window_heat(vehicle_id, enable=on)
        )
