"""Abstract interface every vehicle backend (brand/API) has to implement.

To support another brand, add a package under ``wattfish.providers`` that
subclasses :class:`VehicleProvider` and register it in
``wattfish/providers/__init__.py``. Nothing else (backend, CLI, QML) changes.
"""

from __future__ import annotations

import abc
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any

from .errors import NotSupportedError
from .models import ClimateLimits, Feature

if TYPE_CHECKING:
    from .models import ClimateRequest, Seat, VehicleInfo, VehicleStatus
    from .schedule import Schedule


@dataclass
class SettingField:
    """One input of the login form, rendered generically by the QML LoginPage."""

    key: str
    label: str                       # English source text, translated in QML via qsTranslate
    kind: str = "text"               # text | password | email | choice
    choices: list[dict[str, str]] = field(default_factory=list)  # [{value, label}]
    default: str = ""
    required: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Return all fields as a JSON-compatible dict (for the QML LoginPage)."""
        return asdict(self)


class VehicleProvider(abc.ABC):
    """Interface of a vehicle backend.

    ``vehicle_id`` is always an id from :meth:`list_vehicles`. All methods that
    talk to the server raise subclasses of ``ProviderError`` (``core.errors``),
    never exceptions of the vendor library.
    """

    #: Registry id, stored in the config
    id: str = ""
    #: Human readable name shown in the UI
    name: str = ""

    def __init__(self, settings: dict[str, Any]) -> None:
        """Store the login settings; does not connect yet.

        Args:
            settings: Values of the login form, keys as in :meth:`settings_schema`.
                Copied, so later changes by the caller have no effect.
        """
        self.settings = dict(settings)

    # ---- description ---------------------------------------------------
    @classmethod
    @abc.abstractmethod
    def settings_schema(cls) -> list[SettingField]:
        """Fields needed to log in (user name, password, region …).

        Returns:
            The input fields in the order they are shown.
        """

    def capabilities(self, vehicle_id: str) -> set[Feature]:
        """Tell which functions the vehicle offers; the UI hides all others.

        Args:
            vehicle_id: Vehicle to describe.

        Returns:
            Supported features. May grow after a status was read.
        """
        return {Feature.STATUS}

    def climate_limits(self, vehicle_id: str) -> ClimateLimits:
        """Tell which climate and seat heating values the vehicle accepts.

        Args:
            vehicle_id: Vehicle to describe.

        Returns:
            Value ranges for the controls of the UI.
        """
        return ClimateLimits()

    # ---- session ---------------------------------------------------------
    @abc.abstractmethod
    async def login(self) -> None:
        """Log in with the settings passed to the constructor.

        Raises:
            AuthError: The credentials were refused.
            ProviderError: The server could not be reached.
        """

    async def logout(self) -> None:  # noqa: B027 - optional hook
        """End the session. Optional, does nothing by default."""
        pass

    async def close(self) -> None:  # noqa: B027 - optional hook
        """Release connections; the provider is not used afterwards. Optional."""
        pass

    # ---- data ------------------------------------------------------------
    @abc.abstractmethod
    async def list_vehicles(self) -> list[VehicleInfo]:
        """Read the vehicles of the account.

        Returns:
            All vehicles, empty if the account has none.
        """

    @abc.abstractmethod
    async def get_status(self, vehicle_id: str, *, fresh: bool) -> VehicleStatus:
        """``fresh=False``: cheap cached data; ``True``: wake the car.

        Args:
            vehicle_id: Vehicle to read.
            fresh: Whether to wake the car for live data (takes up to ~30 s).

        Returns:
            Status with ``timestamp`` = time of the data; unknown values are None.
        """

    # ---- commands (default: not supported) -------------------------------
    # A command may return the vehicle status reported in its reply (if the
    # API sends one). The backend takes it over instead of reading the status
    # again when it shows the requested state; None = read the status.
    async def lock(self, vehicle_id: str) -> VehicleStatus | None:
        """Lock the vehicle.

        Args:
            vehicle_id: Vehicle to lock.

        Returns:
            Status from the command's reply, or None.
        """
        raise NotSupportedError("lock")

    async def unlock(self, vehicle_id: str) -> VehicleStatus | None:
        """Unlock the vehicle.

        Args:
            vehicle_id: Vehicle to unlock.

        Returns:
            Status from the command's reply, or None.
        """
        raise NotSupportedError("unlock")

    async def open_tailgate(self, vehicle_id: str) -> VehicleStatus | None:
        """Open the tailgate.

        Args:
            vehicle_id: Vehicle to control.

        Returns:
            Status from the command's reply, or None.
        """
        raise NotSupportedError("open_tailgate")

    async def set_climate(self, vehicle_id: str, request: ClimateRequest) -> VehicleStatus | None:
        """Start or stop the climate control.

        Args:
            vehicle_id: Vehicle to control.
            request: On/off, target temperature and fan level.

        Returns:
            Status from the command's reply, or None.
        """
        raise NotSupportedError("set_climate")

    async def defrost(self, vehicle_id: str) -> VehicleStatus | None:
        """Start defrosting the windscreen.

        Args:
            vehicle_id: Vehicle to control.

        Returns:
            Status from the command's reply, or None.
        """
        raise NotSupportedError("defrost")

    async def set_seat_heating(self, vehicle_id: str, seat: Seat, level: int) -> VehicleStatus | None:
        """Set the heating level of one seat.

        Args:
            vehicle_id: Vehicle to control.
            seat: Seat to heat.
            level: 0 = off, up to ``ClimateLimits.seat_heat_levels_*``.

        Returns:
            Status from the command's reply, or None.
        """
        raise NotSupportedError("set_seat_heating")

    async def set_steering_wheel_heating(self, vehicle_id: str, on: bool) -> VehicleStatus | None:
        """Switch the steering wheel heating.

        Args:
            vehicle_id: Vehicle to control.
            on: True = on, False = off.

        Returns:
            Status from the command's reply, or None.
        """
        raise NotSupportedError("set_steering_wheel_heating")

    async def set_rear_window_heating(self, vehicle_id: str, on: bool) -> VehicleStatus | None:
        """Switch the rear window heating.

        Args:
            vehicle_id: Vehicle to control.
            on: True = on, False = off.

        Returns:
            Status from the command's reply, or None.
        """
        raise NotSupportedError("set_rear_window_heating")

    async def set_charging(self, vehicle_id: str, on: bool) -> VehicleStatus | None:
        """Start or stop charging.

        Args:
            vehicle_id: Vehicle to control.
            on: True = start (the cable has to be plugged in), False = stop.

        Returns:
            Status from the command's reply, or None.
        """
        raise NotSupportedError("set_charging")

    # ---- vehicle-side timers (Feature.CLIMATE_SCHEDULE) -------------------
    async def list_schedules(self, vehicle_id: str) -> list[Schedule]:
        """Read the timers stored in the vehicle or its cloud.

        Args:
            vehicle_id: Vehicle to read.

        Returns:
            All timers of the vehicle.
        """
        raise NotSupportedError("list_schedules")

    async def set_schedule(self, vehicle_id: str, schedule: Schedule) -> None:
        """Create or replace a timer in the vehicle or its cloud.

        Args:
            vehicle_id: Vehicle the timer belongs to.
            schedule: Timer to store; an existing one with the same id is replaced.
        """
        raise NotSupportedError("set_schedule")

    async def delete_schedule(self, vehicle_id: str, schedule_id: str) -> None:
        """Delete a timer from the vehicle or its cloud.

        Args:
            vehicle_id: Vehicle the timer belongs to.
            schedule_id: ``Schedule.id`` of the timer.
        """
        raise NotSupportedError("delete_schedule")
