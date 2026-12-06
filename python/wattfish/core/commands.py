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
    type: ClassVar[str]
    feature: ClassVar[Feature]
    #: Opens the vehicle -> needs the security code (if set), never in timers
    security_relevant: ClassVar[bool] = False

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        _REGISTRY[cls.type] = cls

    @abc.abstractmethod
    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        """Execute; returns the status from the command's reply, if any."""

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        """Does ``status`` show that this command took effect?

        True = the requested state is reported, False = it is not, None = the
        status cannot tell (unknown value or no observable state). Used when the
        backend reported an error although the vehicle may have executed the
        command anyway.
        """
        return None

    def to_dict(self) -> dict[str, Any]:
        data = {"type": self.type}
        for f in fields(self):  # type: ignore[arg-type]
            value = getattr(self, f.name)
            data[f.name] = value.value if isinstance(value, Seat) else value
        return data


@dataclass
class LockCommand(Command):
    type: ClassVar[str] = "lock"
    feature: ClassVar[Feature] = Feature.LOCK

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        return await provider.lock(vehicle_id)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        return _same(status and status.locked, True)


@dataclass
class UnlockCommand(Command):
    type: ClassVar[str] = "unlock"
    feature: ClassVar[Feature] = Feature.UNLOCK
    security_relevant: ClassVar[bool] = True

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        return await provider.unlock(vehicle_id)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        return _same(status and status.locked, False)


@dataclass
class TailgateCommand(Command):
    type: ClassVar[str] = "tailgate"
    feature: ClassVar[Feature] = Feature.TAILGATE
    security_relevant: ClassVar[bool] = True

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        return await provider.open_tailgate(vehicle_id)


@dataclass
class ClimateCommand(Command):
    on: bool = True
    temperature_c: int | None = None
    fan_level: int | None = None
    type: ClassVar[str] = "climate"
    feature: ClassVar[Feature] = Feature.CLIMATE

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        return await provider.set_climate(
            vehicle_id, ClimateRequest(self.on, self.temperature_c, self.fan_level)
        )

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        return _same(status and status.climate_on, self.on)


@dataclass
class DefrostCommand(Command):
    type: ClassVar[str] = "defrost"
    feature: ClassVar[Feature] = Feature.DEFROST

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        return await provider.defrost(vehicle_id)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        return _same(status and status.climate_on, True)


@dataclass
class SeatHeatingCommand(Command):
    seat: Seat = Seat.FRONT_LEFT
    level: int = 0
    type: ClassVar[str] = "seat_heating"
    feature: ClassVar[Feature] = Feature.SEAT_HEATING_FRONT

    def __post_init__(self) -> None:
        self.seat = Seat(self.seat)

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        return await provider.set_seat_heating(vehicle_id, self.seat, self.level)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        reported = status.seat_heating.get(self.seat.value) if status else None
        if reported is None:
            return None
        if self.seat.is_rear:  # rear seats are on/off; the car reports its own level
            return (reported > 0) == (self.level > 0)
        return reported == self.level


@dataclass
class SteeringWheelHeatingCommand(Command):
    on: bool = True
    type: ClassVar[str] = "steering_wheel_heating"
    feature: ClassVar[Feature] = Feature.STEERING_WHEEL_HEATING

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        return await provider.set_steering_wheel_heating(vehicle_id, self.on)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        return _same(status and status.steering_wheel_heating, self.on)


@dataclass
class RearWindowHeatingCommand(Command):
    on: bool = True
    type: ClassVar[str] = "rear_window_heating"
    feature: ClassVar[Feature] = Feature.REAR_WINDOW_HEATING

    async def run(self, provider: VehicleProvider, vehicle_id: str) -> VehicleStatus | None:
        return await provider.set_rear_window_heating(vehicle_id, self.on)

    def confirmed_by(self, status: VehicleStatus | None) -> bool | None:
        return _same(status and status.rear_window_heating, self.on)


def _same(reported: Any, expected: bool) -> bool | None:
    """Compare a reported boolean state; None if the state is unknown."""
    if reported is None or reported == {}:
        return None
    return bool(reported) == expected


def command_from_dict(data: dict[str, Any]) -> Command:
    data = dict(data)
    try:
        cls = _REGISTRY[data.pop("type")]
    except KeyError as exc:
        raise ValueError(f"unknown command type: {exc}") from None
    return cls(**data)


async def execute(provider: VehicleProvider, vehicle_id: str, command: Command) -> VehicleStatus | None:
    return await command.run(provider, vehicle_id)


def to_json_list(commands: list[Command]) -> list[dict[str, Any]]:
    return [c.to_dict() for c in commands]


__all__ = [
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
