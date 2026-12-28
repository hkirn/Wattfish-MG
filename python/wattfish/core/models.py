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
    CHARGING_CONTROL = "charging_control"    # start and stop charging
    POSITION = "position"   # GPS position of the parked/driving vehicle
    # Timer executed by the vehicle/cloud itself (see core.schedule)
    CLIMATE_SCHEDULE = "climate_schedule"


class Seat(str, enum.Enum):
    """Seats with heating; the values are used in JSON and by the QML pages."""

    FRONT_LEFT = "front_left"
    FRONT_RIGHT = "front_right"
    REAR_LEFT = "rear_left"
    REAR_RIGHT = "rear_right"

    @property
    def is_rear(self) -> bool:
        """True for the rear seats, which only know on/off heating."""
        return self in (Seat.REAR_LEFT, Seat.REAR_RIGHT)


@dataclass
class VehicleInfo:
    """A vehicle of the account.

    Attributes:
        id: Provider-specific id used in all calls (SAIC: the VIN).
        name: Name shown to the user.
        model: Model name, None if unknown.
        brand: Brand name, None if unknown.
    """

    id: str
    name: str
    model: str | None = None
    brand: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return all fields as a JSON-compatible dict (for QML)."""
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
        """Return all fields as a JSON-compatible dict (for QML)."""
        return asdict(self)


#: Fields of ``VehicleStatus`` that only make sense together.
POSITION_FIELDS = ("latitude", "longitude", "position_timestamp", "gps_fix", "gps_satellites")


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
    # minutes until charging is finished; 0 = not charging or not reported (so
    # that a merged status does not keep an old value)
    charging_minutes_left: int | None = None
    # AC charging current limit in A as set in the vehicle (display only); 0 = no limit
    charge_current_limit: int | None = None
    odometer_km: float | None = None
    battery_voltage: float | None = None  # 12 V battery
    # bar by position (front_left, front_right, rear_left, rear_right); only valid ones
    tyre_pressures: dict[str, float] = field(default_factory=dict)
    seat_heating: dict[str, int] = field(default_factory=dict)
    steering_wheel_heating: bool | None = None
    rear_window_heating: bool | None = None
    latitude: float | None = None
    longitude: float | None = None
    # belongs to latitude/longitude, see POSITION_FIELDS
    position_timestamp: int | None = None  # epoch seconds of the GPS position
    gps_fix: bool | None = None            # GPS reception when it was recorded
    gps_satellites: int | None = None
    timestamp: int | None = None          # epoch seconds of the data

    def to_dict(self) -> dict[str, Any]:
        """Return all fields as a JSON-compatible dict (for QML and the CLI)."""
        return asdict(self)

    def merged_with(self, other: VehicleStatus) -> VehicleStatus:
        """Return a copy where known values of ``other`` override this one.

        Args:
            other: Newer, possibly partial status. Its None and empty values are
                ignored; door, window, seat and tyre maps are merged per entry.
                A position replaces the old one including its time and GPS
                details, so that an old time never appears at a new position.

        Returns:
            New status; neither input is changed.
        """
        data = self.to_dict()
        for key, value in other.to_dict().items():
            if value is None or value == {}:
                continue
            if isinstance(value, dict):
                data[key] = {**data.get(key, {}), **value}
            else:
                data[key] = value
        if other.has_position:
            data.update(other.position_values())
        return VehicleStatus(**data)

    @property
    def has_position(self) -> bool:
        """True if the status contains coordinates."""
        return self.latitude is not None and self.longitude is not None

    def position_values(self) -> dict[str, Any]:
        """Return the fields that describe the GPS position (``POSITION_FIELDS``)."""
        return {name: getattr(self, name) for name in POSITION_FIELDS}


@dataclass
class ClimateRequest:
    """Climate settings passed to a provider.

    Attributes:
        on: True = start, False = stop (the other values are ignored then).
        temperature_c: Target temperature in °C; None = default of the vehicle.
        fan_level: Fan level 1..``ClimateLimits.fan_levels``; None = provider default.
    """

    on: bool
    temperature_c: int | None = None
    fan_level: int | None = None
