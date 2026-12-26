"""Vehicle commands as serialisable data.

Every action of the UI is expressed as a command object and run through
:func:`execute`. A timer (see ``core.schedule``) stores the very same objects
as JSON and later runs them headless via ``wattfish-cli`` — so whatever the UI
can do, a schedule can do as well.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, fields
from typing import TYPE_CHECKING, Any, ClassVar

from .models import ClimateRequest, Feature, Seat

if TYPE_CHECKING:
    from .models import VehicleStatus
    from .provider import VehicleProvider

_REGISTRY: dict[str, type[Command]] = {}


class Command(abc.ABC):
    """Base class of all vehicle commands; subclasses register by their ``type``."""

    type: ClassVar[str]
    feature: ClassVar[Feature]
    #: Opens the vehicle -> needs the security code (if set), never in timers
    security_relevant: ClassVar[bool] = False
    #: The reply does not prove the effect: success is only reported after a
    #: live status that does not contradict the command
    needs_confirmation: ClassVar[bool] = False
    #: Seconds the vehicle needs until it reports the new state
    settle_seconds: ClassVar[float] = 0.0

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Add the new command class to the registry used by :func:`command_from_dict`.

        Args:
            kwargs: Class keyword arguments, passed on to ``object`` (none are used).
        """
        super().__init_subclass__(**kwargs)
        _REGISTRY[cls.type] = cls

    @abc.abstractmethod
    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        """Execute; returns the status from the command's reply, if any.

        Args:
            provider: Logged-in (or self-logging-in) provider that talks to the car.
            vehicle_id: Provider-specific vehicle id (SAIC: the VIN).

        Raises:
            ProviderError: The command failed, was refused or is not supported.
        """

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        """Does ``status`` show that this command took effect?

        True = the requested state is reported, False = it is not, None = the
        status cannot tell (unknown value or no observable state). Used when the
        backend reported an error although the vehicle may have executed the
        command anyway.

        Args:
            status: Status read after the command or contained in its reply; None
                if no status is available.
        """
        return None

    def to_dict(self) -> dict[str, Any]:
        """Serialise the command, the reverse of :func:`command_from_dict`.

        Returns:
            JSON-compatible dict with ``type`` and all fields of the command.
        """
        data = {"type": self.type}
        for f in fields(self):  # type: ignore[arg-type]
            value = getattr(self, f.name)
            data[f.name] = value.value if isinstance(value, Seat) else value
        return data


@dataclass
class LockCommand(Command):
    """Lock the vehicle. Has no parameters."""

    type: ClassVar[str] = "lock"
    feature: ClassVar[Feature] = Feature.LOCK

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        """Lock the vehicle; see :meth:`Command.run`.

        Args:
            provider: Provider that executes the command.
            vehicle_id: Vehicle to lock.

        Returns:
            Status from the command's reply, or None.
        """
        return await provider.lock(vehicle_id)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        """Check whether the vehicle is reported as locked.

        Args:
            status: Status after the command, or None.

        Returns:
            True/False, or None if the lock state is unknown.
        """
        return _same(status and status.locked, True)


@dataclass
class UnlockCommand(Command):
    """Unlock the vehicle (needs the security code if set). Has no parameters."""

    type: ClassVar[str] = "unlock"
    feature: ClassVar[Feature] = Feature.UNLOCK
    security_relevant: ClassVar[bool] = True

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        """Unlock the vehicle; see :meth:`Command.run`.

        The caller has to verify the security code before.

        Args:
            provider: Provider that executes the command.
            vehicle_id: Vehicle to unlock.

        Returns:
            Status from the command's reply, or None.
        """
        return await provider.unlock(vehicle_id)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        """Check whether the vehicle is reported as unlocked.

        Args:
            status: Status after the command, or None.

        Returns:
            True/False, or None if the lock state is unknown.
        """
        return _same(status and status.locked, False)


@dataclass
class TailgateCommand(Command):
    """Open the tailgate (needs the security code if set). Has no parameters.

    ``confirmed_by`` is not overridden: the result counts as not observable.
    """

    type: ClassVar[str] = "tailgate"
    feature: ClassVar[Feature] = Feature.TAILGATE
    security_relevant: ClassVar[bool] = True

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        """Open the tailgate; see :meth:`Command.run`.

        The caller has to verify the security code before.

        Args:
            provider: Provider that executes the command.
            vehicle_id: Vehicle whose tailgate is opened.

        Returns:
            Status from the command's reply, or None.
        """
        return await provider.open_tailgate(vehicle_id)


@dataclass
class ClimateCommand(Command):
    """Switch the climate control on or off.

    Attributes:
        on: True = start, False = stop (the other values are ignored then).
        temperature_c: Target temperature in °C; None = default of the vehicle.
        fan_level: Fan level 1..``ClimateLimits.fan_levels``; None = provider default.
    """

    on: bool = True
    temperature_c: int | None = None
    fan_level: int | None = None
    type: ClassVar[str] = "climate"
    feature: ClassVar[Feature] = Feature.CLIMATE

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        """Start or stop the climate control; see :meth:`Command.run`.

        Args:
            provider: Provider that executes the command.
            vehicle_id: Vehicle to control.

        Returns:
            Status from the command's reply, or None.
        """
        return await provider.set_climate(
            vehicle_id, ClimateRequest(self.on, self.temperature_c, self.fan_level)
        )

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        """Check whether the climate control is reported in the requested state.

        Only on/off is compared; the status has no target temperature or fan level.

        Args:
            status: Status after the command, or None.

        Returns:
            True/False, or None if the climate state is unknown.
        """
        return _same(status and status.climate_on, self.on)


@dataclass
class DefrostCommand(Command):
    """Start defrosting the windscreen. Has no parameters."""

    type: ClassVar[str] = "defrost"
    feature: ClassVar[Feature] = Feature.DEFROST

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        """Start the windscreen defrost; see :meth:`Command.run`.

        Args:
            provider: Provider that executes the command.
            vehicle_id: Vehicle to defrost.

        Returns:
            Status from the command's reply, or None.
        """
        return await provider.defrost(vehicle_id)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        """Check whether the climate control runs (defrosting is reported as climate).

        Args:
            status: Status after the command, or None.

        Returns:
            True/False, or None if the climate state is unknown.
        """
        return _same(status and status.climate_on, True)


@dataclass
class SeatHeatingCommand(Command):
    """Set the heating level of one seat.

    Attributes:
        seat: Seat to heat; its string value (e.g. "front_left") works as well.
        level: 0 = off, higher = warmer, up to the limits of the vehicle (rear
            seats: any value above 0 means on).
    """

    seat: Seat = Seat.FRONT_LEFT
    level: int = 0
    type: ClassVar[str] = "seat_heating"
    feature: ClassVar[Feature] = Feature.SEAT_HEATING_FRONT

    def __post_init__(self) -> None:
        """Convert ``seat`` from its JSON string to :class:`Seat`.

        Raises:
            ValueError: ``seat`` is not a known seat.
        """
        self.seat = Seat(self.seat)

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        """Set the seat heating; see :meth:`Command.run`.

        Args:
            provider: Provider that executes the command.
            vehicle_id: Vehicle to control.

        Returns:
            Status from the command's reply, or None.
        """
        return await provider.set_seat_heating(vehicle_id, self.seat, self.level)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        """Check whether the seat reports the requested level (rear: on/off only).

        Args:
            status: Status after the command, or None.

        Returns:
            True/False, or None if the level of this seat is unknown.
        """
        reported = status.seat_heating.get(self.seat.value) if status else None
        if reported is None:
            return None
        if self.seat.is_rear:  # rear seats are on/off; the car reports its own level
            return (reported > 0) == (self.level > 0)
        return reported == self.level


@dataclass
class SteeringWheelHeatingCommand(Command):
    """Switch the steering wheel heating.

    Attributes:
        on: True = on, False = off.
    """

    on: bool = True
    type: ClassVar[str] = "steering_wheel_heating"
    feature: ClassVar[Feature] = Feature.STEERING_WHEEL_HEATING

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        """Switch the steering wheel heating; see :meth:`Command.run`.

        Args:
            provider: Provider that executes the command.
            vehicle_id: Vehicle to control.

        Returns:
            Status from the command's reply, or None.
        """
        return await provider.set_steering_wheel_heating(vehicle_id, self.on)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        """Check whether the steering wheel heating is in the requested state.

        Args:
            status: Status after the command, or None.

        Returns:
            True/False, or None if the state is unknown.
        """
        return _same(status and status.steering_wheel_heating, self.on)


@dataclass
class RearWindowHeatingCommand(Command):
    """Switch the rear window heating.

    Attributes:
        on: True = on, False = off.
    """

    on: bool = True
    type: ClassVar[str] = "rear_window_heating"
    feature: ClassVar[Feature] = Feature.REAR_WINDOW_HEATING

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        """Switch the rear window heating; see :meth:`Command.run`.

        Args:
            provider: Provider that executes the command.
            vehicle_id: Vehicle to control.

        Returns:
            Status from the command's reply, or None.
        """
        return await provider.set_rear_window_heating(vehicle_id, self.on)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        """Check whether the rear window heating is in the requested state.

        Args:
            status: Status after the command, or None.

        Returns:
            True/False, or None if the state is unknown.
        """
        return _same(status and status.rear_window_heating, self.on)


@dataclass
class ChargingCommand(Command):
    """Start or stop charging.

    Attributes:
        on: True = start (the cable has to be plugged in), False = stop.
    """

    on: bool = True
    type: ClassVar[str] = "charging"
    feature: ClassVar[Feature] = Feature.CHARGING_CONTROL
    needs_confirmation: ClassVar[bool] = True
    settle_seconds: ClassVar[float] = 10.0

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        """Start or stop charging; see :meth:`Command.run`.

        Args:
            provider: Provider that executes the command.
            vehicle_id: Vehicle to control.

        Returns:
            Status from the command's reply, or None.
        """
        return await provider.set_charging(vehicle_id, self.on)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        """Check whether the vehicle is charging or not, as requested.

        Args:
            status: Status after the command, or None.

        Returns:
            True/False, or None if the charging state is unknown.
        """
        return _same(status and status.charging, self.on)


def _same(reported: Any, expected: bool) -> bool | None:
    """Compare a reported boolean state; None if the state is unknown.

    Args:
        reported: Value from the status; None (or an empty dict) = unknown.
        expected: State the command requested.

    Returns:
        Whether both match, or None if the state is unknown.
    """
    if reported is None or reported == {}:
        return None
    return bool(reported) == expected


def command_from_dict(data: dict[str, Any]) -> Command:
    """Create a command from its serialised form (QML, CLI, stored timers).

    Args:
        data: Dict with ``type`` (e.g. "climate") and the fields of that
            command, e.g. ``{"type": "climate", "on": True}``. Not modified.

    Returns:
        The matching command object.

    Raises:
        ValueError: ``type`` is missing or unknown, or a value is invalid.
        TypeError: ``data`` has fields the command does not know.
    """
    data = dict(data)
    try:
        cls = _REGISTRY[data.pop("type")]
    except KeyError as exc:
        raise ValueError(f"unknown command type: {exc}") from None
    return cls(**data)


async def execute(provider: VehicleProvider, vehicle_id: str, command: Command) -> VehicleStatus | None:
    """Run ``command``; function form of :meth:`Command.run`.

    Args:
        provider: Provider that executes the command.
        vehicle_id: Vehicle to control.
        command: Command to run.

    Returns:
        Status from the command's reply, or None.

    Raises:
        ProviderError: The command failed, was refused or is not supported.
    """
    return await command.run(provider, vehicle_id)


def to_json_list(commands: list[Command]) -> list[dict[str, Any]]:
    """Serialise several commands.

    Args:
        commands: Commands in the order they are to be executed.

    Returns:
        One JSON-compatible dict per command, see :meth:`Command.to_dict`.
    """
    return [c.to_dict() for c in commands]


__all__ = [
    "ChargingCommand",
    "ClimateCommand",
    "Command",
    "DefrostCommand",
    "LockCommand",
    "RearWindowHeatingCommand",
    "SeatHeatingCommand",
    "SteeringWheelHeatingCommand",
    "TailgateCommand",
    "UnlockCommand",
    "command_from_dict",
    "execute",
]
