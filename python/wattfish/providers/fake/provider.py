"""Simulated vehicle for UI development in the emulator and for tests.

Enabled with ``WATTFISH_DEMO=1``. Any user name works; password "wrong" fails.
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any

from wattfish.core.errors import AuthError, RequestRejectedError
from wattfish.core.models import (
    ClimateLimits,
    ClimateRequest,
    Feature,
    Seat,
    VehicleInfo,
    VehicleStatus,
)
from wattfish.core.provider import SettingField, VehicleProvider


class FakeProvider(VehicleProvider):
    id = "demo"
    name = "Demo vehicle"

    def __init__(self, settings: dict[str, Any]) -> None:
        super().__init__(settings)
        self.delay = float(os.environ.get("WATTFISH_DEMO_DELAY", "1.0"))
        self.logged_in = False
        self.calls: list[tuple[str, Any]] = []
        self.status = VehicleStatus(
            soc=78.0,
            range_km=312.0,
            locked=True,
            doors_open={"front_left": False, "front_right": False,
                        "rear_left": False, "rear_right": False},
            windows_open={"front_left": False, "front_right": False,
                          "rear_left": False, "rear_right": False},
            tailgate_open=False,
            bonnet_open=False,
            interior_temp=9.0,
            exterior_temp=4.0,
            climate_on=False,
            charging=False,
            plugged_in=False,
            powered_on=False,
            odometer_km=12345.6,
            battery_voltage=12.6,
            seat_heating={s.value: 0 for s in Seat},
            steering_wheel_heating=False,
            rear_window_heating=False,
        )

    @classmethod
    def settings_schema(cls) -> list[SettingField]:
        return [
            SettingField("username", "User name"),
            SettingField("password", "Password", kind="password", required=False),
        ]

    async def _wait(self) -> None:
        if self.delay:
            await asyncio.sleep(self.delay)

    async def login(self) -> None:
        await self._wait()
        if self.settings.get("password") == "wrong":
            raise AuthError("invalid credentials")
        self.logged_in = True

    def capabilities(self, vehicle_id: str) -> set[Feature]:
        return set(Feature) - {Feature.CLIMATE_SCHEDULE}

    def climate_limits(self, vehicle_id: str) -> ClimateLimits:
        return ClimateLimits(temp_min=17, temp_max=31, temp_default=22)

    async def list_vehicles(self) -> list[VehicleInfo]:
        return [VehicleInfo(id="DEMO0000000000001", name="MG4 Electric", model="MG4", brand="MG")]

    async def get_status(self, vehicle_id: str, *, fresh: bool) -> VehicleStatus:
        if fresh:
            await self._wait()
        self.status.timestamp = int(time.time())
        return VehicleStatus(**self.status.to_dict())

    async def _command(self, name: str, arg: Any = None) -> None:
        self.calls.append((name, arg))
        await self._wait()

    def _reply(self) -> VehicleStatus:
        """Like SAIC, the reply of a command carries the vehicle status."""
        self.status.timestamp = int(time.time())
        return VehicleStatus(**self.status.to_dict())

    async def lock(self, vehicle_id: str) -> VehicleStatus | None:
        if any(self.status.doors_open.values()):
            raise RequestRejectedError("door open")
        await self._command("lock")
        self.status.locked = True
        return self._reply()

    async def unlock(self, vehicle_id: str) -> VehicleStatus | None:
        await self._command("unlock")
        self.status.locked = False
        return self._reply()

    async def open_tailgate(self, vehicle_id: str) -> VehicleStatus | None:
        await self._command("tailgate")
        self.status.tailgate_open = True
        return self._reply()

    async def set_climate(self, vehicle_id: str, request: ClimateRequest) -> VehicleStatus | None:
        await self._command("climate", request)
        self.status.climate_on = request.on
        return self._reply()

    async def defrost(self, vehicle_id: str) -> VehicleStatus | None:
        await self._command("defrost")
        self.status.climate_on = True
        return self._reply()

    async def set_seat_heating(self, vehicle_id: str, seat: Seat, level: int) -> VehicleStatus | None:
        await self._command("seat_heating", (seat, level))
        self.status.seat_heating[seat.value] = level
        return self._reply()

    async def set_steering_wheel_heating(self, vehicle_id: str, on: bool) -> VehicleStatus | None:
        await self._command("steering_wheel_heating", on)
        self.status.steering_wheel_heating = on
        return self._reply()

    async def set_rear_window_heating(self, vehicle_id: str, on: bool) -> VehicleStatus | None:
        await self._command("rear_window_heating", on)
        self.status.rear_window_heating = on
        return self._reply()
