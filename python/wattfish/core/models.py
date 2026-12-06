"""Brand-neutral data models shared by all vehicle providers.

Nothing in here may depend on a specific vendor library. Providers translate
their API responses into these types; the UI and the CLI only see these.
"""

from __future__ import annotations

import enum
from dataclasses import asdict, dataclass, field
from typing import Any


class Feature(str, enum.Enum):
    """Capabilities a provider/vehicle may support. The UI hides the rest."""

    STATUS = "status"
    LOCK = "lock"
    UNLOCK = "unlock"
    TAILGATE = "tailgate"
    CLIMATE = "climate"
    DEFROST = "defrost"
    SEAT_HEATING_FRONT = "seat_heating_front"
    SEAT_HEATING_REAR = "seat_heating_rear"
    STEERING_WHEEL_HEATING = "steering_wheel_heating"
    REAR_WINDOW_HEATING = "rear_window_heating"
    # Timer executed by the vehicle/cloud itself (see core.schedule)
    CLIMATE_SCHEDULE = "climate_schedule"


class Seat(str, enum.Enum):
    FRONT_LEFT = "front_left"
    FRONT_RIGHT = "front_right"
    REAR_LEFT = "rear_left"
    REAR_RIGHT = "rear_right"

    @property
    def is_rear(self) -> bool:
        return self in (Seat.REAR_LEFT, Seat.REAR_RIGHT)


@dataclass
class VehicleInfo:
    id: str
    name: str
    model: str | None = None
    brand: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ClimateLimits:
    """Value ranges the vehicle accepts; the UI builds its controls from it."""

    temp_min: int = 16
    temp_max: int = 28
    temp_default: int = 22
    fan_levels: int = 5          # 1..fan_levels
    seat_heat_levels_front: int = 3   # 0..n
    seat_heat_levels_rear: int = 1    # 0..n (1 = on/off only)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class VehicleStatus:
    """Snapshot of the vehicle. Every field is optional: None = unknown."""

    soc: float | None = None              # state of charge in %
    range_km: float | None = None         # electric range
    locked: bool | None = None
    doors_open: dict[str, bool] = field(default_factory=dict)
    windows_open: dict[str, bool] = field(default_factory=dict)
    tailgate_open: bool | None = None
    bonnet_open: bool | None = None
    interior_temp: float | None = None
    exterior_temp: float | None = None
    climate_on: bool | None = None
    charging: bool | None = None
    plugged_in: bool | None = None
    # vehicle switched on (ready / ignition); remote lock and climate commands
    # are refused while it is on
    powered_on: bool | None = None
    # charging power in kW while charging; 0.0 when not charging (so that a
    # merged status does not keep the last power after charging ended)
    charging_power_kw: float | None = None
    odometer_km: float | None = None
    battery_voltage: float | None = None  # 12 V battery
    seat_heating: dict[str, int] = field(default_factory=dict)
    steering_wheel_heating: bool | None = None
    rear_window_heating: bool | None = None
    latitude: float | None = None
    longitude: float | None = None
    timestamp: int | None = None          # epoch seconds of the data

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def merged_with(self, other: VehicleStatus) -> VehicleStatus:
        """Return a copy where known values of ``other`` override this one."""
        data = self.to_dict()
        for key, value in other.to_dict().items():
            if value is None or value == {}:
                continue
            if isinstance(value, dict):
                data[key] = {**data.get(key, {}), **value}
            else:
                data[key] = value
        return VehicleStatus(**data)


@dataclass
class ClimateRequest:
    on: bool
    temperature_c: int | None = None
    fan_level: int | None = None
