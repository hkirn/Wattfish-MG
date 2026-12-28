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
    """Demo vehicle that keeps its state in memory and executes every command."""

    id = "demo"
    name = "Demo vehicle"

    def __init__(self, settings: dict[str, Any]) -> None:
        """Create the demo vehicle in a locked, parked state.

        ``WATTFISH_DEMO_DELAY`` sets the simulated response time in seconds (1.0).

        Args:
            settings: Values of the login form (``username``, ``password``).
        """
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
            plugged_in=True,
            charging_power_kw=0.0,
            charging_minutes_left=0,
            charge_current_limit=0,
            powered_on=False,
            odometer_km=12345.6,
            battery_voltage=12.6,
            tyre_pressures={"front_left": 2.72, "front_right": 2.8,
                            "rear_left": 2.68, "rear_right": 2.64},
            seat_heating={s.value: 0 for s in Seat},
            steering_wheel_heating=False,
            rear_window_heating=False,
            # public landmark (Brandenburg Gate), not a real car
            latitude=52.51627,
            longitude=13.37770,
            position_timestamp=int(time.time()) - 720,
            gps_fix=True,
            gps_satellites=8,
        )

    @classmethod
    def settings_schema(cls) -> list[SettingField]:
        """Return the login fields: user name and optional password."""
        return [
            SettingField("username", "User name"),
            SettingField("password", "Password", kind="password", required=False),
        ]

    async def _wait(self) -> None:
        """Simulate the response time of a real car."""
        if self.delay:
            await asyncio.sleep(self.delay)

    async def login(self) -> None:
        """Accept any login except the password "wrong".

        Raises:
            AuthError: The password is "wrong".
        """
        await self._wait()
        if self.settings.get("password") == "wrong":
            raise AuthError("invalid credentials")
        self.logged_in = True

    def capabilities(self, vehicle_id: str) -> set[Feature]:
        """Offer everything except timers stored in the vehicle.

        Args:
            vehicle_id: Ignored, there is only one demo vehicle.

        Returns:
            The supported features.
        """
        return set(Feature) - {Feature.CLIMATE_SCHEDULE}

    def climate_limits(self, vehicle_id: str) -> ClimateLimits:
        """Return the limits of an MG4.

        Args:
            vehicle_id: Ignored, there is only one demo vehicle.

        Returns:
            The value ranges for the climate controls.
        """
        return ClimateLimits(temp_min=17, temp_max=31, temp_default=22)

    async def list_vehicles(self) -> list[VehicleInfo]:
        """Return the single demo vehicle."""
        return [VehicleInfo(id="DEMO0000000000001", name="MG4 Electric", model="MG4", brand="MG")]

    async def get_status(self, vehicle_id: str, *, fresh: bool) -> VehicleStatus:
        """Return the simulated state with the current time.

        Args:
            vehicle_id: Ignored, there is only one demo vehicle.
            fresh: True simulates the delay of waking up the car.

        Returns:
            Copy of the simulated status.
        """
        if fresh:
            await self._wait()
            self.status.position_timestamp = int(time.time())
        self.status.timestamp = int(time.time())
        return VehicleStatus(**self.status.to_dict())

    async def _command(self, name: str, arg: Any = None) -> None:
        """Record a command for the tests and simulate its duration.

        Args:
            name: Command name, stored in ``calls``.
            arg: Value of the command, stored with the name.
        """
        self.calls.append((name, arg))
        await self._wait()

    def _reply(self) -> VehicleStatus:
        """Like SAIC, the reply of a command carries the vehicle status.

        Returns:
            Copy of the simulated status with the current time.
        """
        self.status.timestamp = int(time.time())
        return VehicleStatus(**self.status.to_dict())

    async def lock(self, vehicle_id: str) -> VehicleStatus | None:
        """Lock the demo vehicle.

        Args:
            vehicle_id: Ignored, there is only one demo vehicle.

        Returns:
            Status after the command.

        Raises:
            RequestRejectedError: A door is open.
        """
        if any(self.status.doors_open.values()):
            raise RequestRejectedError("door open")
        await self._command("lock")
        self.status.locked = True
        return self._reply()

    async def unlock(self, vehicle_id: str) -> VehicleStatus | None:
        """Unlock the demo vehicle.

        Args:
            vehicle_id: Ignored, there is only one demo vehicle.

        Returns:
            Status after the command.
        """
        await self._command("unlock")
        self.status.locked = False
        return self._reply()

    async def open_tailgate(self, vehicle_id: str) -> VehicleStatus | None:
        """Open the tailgate of the demo vehicle.

        Args:
            vehicle_id: Ignored, there is only one demo vehicle.

        Returns:
            Status after the command.
        """
        await self._command("tailgate")
        self.status.tailgate_open = True
        return self._reply()

    async def set_climate(self, vehicle_id: str, request: ClimateRequest) -> VehicleStatus | None:
        """Switch the simulated climate control.

        Args:
            vehicle_id: Ignored, there is only one demo vehicle.
            request: Only ``on`` changes the state; all values are recorded.

        Returns:
            Status after the command.
        """
        await self._command("climate", request)
        self.status.climate_on = request.on
        return self._reply()

    async def defrost(self, vehicle_id: str) -> VehicleStatus | None:
        """Start the simulated defrost (reported as climate on).

        Args:
            vehicle_id: Ignored, there is only one demo vehicle.

        Returns:
            Status after the command.
        """
        await self._command("defrost")
        self.status.climate_on = True
        return self._reply()

    async def set_seat_heating(self, vehicle_id: str, seat: Seat, level: int) -> VehicleStatus | None:
        """Set a simulated seat heating level.

        Args:
            vehicle_id: Ignored, there is only one demo vehicle.
            seat: Seat to heat.
            level: New level, 0 = off; not limited here.

        Returns:
            Status after the command.
        """
        await self._command("seat_heating", (seat, level))
        self.status.seat_heating[seat.value] = level
        return self._reply()

    async def set_steering_wheel_heating(self, vehicle_id: str, on: bool) -> VehicleStatus | None:
        """Switch the simulated steering wheel heating.

        Args:
            vehicle_id: Ignored, there is only one demo vehicle.
            on: True = on, False = off.

        Returns:
            Status after the command.
        """
        await self._command("steering_wheel_heating", on)
        self.status.steering_wheel_heating = on
        return self._reply()

    async def set_rear_window_heating(self, vehicle_id: str, on: bool) -> VehicleStatus | None:
        """Switch the simulated rear window heating.

        Args:
            vehicle_id: Ignored, there is only one demo vehicle.
            on: True = on, False = off.

        Returns:
            Status after the command.
        """
        await self._command("rear_window_heating", on)
        self.status.rear_window_heating = on
        return self._reply()

    async def set_charging(self, vehicle_id: str, on: bool) -> VehicleStatus | None:
        """Start or stop the simulated charging with fixed values.

        Args:
            vehicle_id: Ignored, there is only one demo vehicle.
            on: True = start, False = stop.

        Returns:
            Always None like the SAIC provider: the status has to be read.
        """
        await self._command("charging", on)
        self.status.charging = on
        self.status.charging_power_kw = 4.6 if on else 0.0
        self.status.charging_minutes_left = 100 if on else 0
        return None
