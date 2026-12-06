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
        return asdict(self)


class VehicleProvider(abc.ABC):
    #: Registry id, stored in the config
    id: str = ""
    #: Human readable name shown in the UI
    name: str = ""

    def __init__(self, settings: dict[str, Any]) -> None:
        self.settings = dict(settings)

    # ---- description ---------------------------------------------------
    @classmethod
    @abc.abstractmethod
    def settings_schema(cls) -> list[SettingField]:
        """Fields needed to log in (user name, password, region …)."""

    def capabilities(self, vehicle_id: str) -> set[Feature]:
        return {Feature.STATUS}

    def climate_limits(self, vehicle_id: str) -> ClimateLimits:
        return ClimateLimits()

    # ---- session ---------------------------------------------------------
    @abc.abstractmethod
    async def login(self) -> None: ...

    async def logout(self) -> None:  # noqa: B027 - optional hook
        pass

    async def close(self) -> None:  # noqa: B027 - optional hook
        pass

    # ---- data ------------------------------------------------------------
    @abc.abstractmethod
    async def list_vehicles(self) -> list[VehicleInfo]: ...

    @abc.abstractmethod
    async def get_status(self, vehicle_id: str, *, fresh: bool) -> VehicleStatus:
        """``fresh=False``: cheap cached data; ``True``: wake the car."""

    # ---- commands (default: not supported) -------------------------------
    # A command may return the vehicle status reported in its reply (if the
    # API sends one). The backend takes it over instead of reading the status
    # again when it shows the requested state; None = read the status.
    async def lock(self, vehicle_id: str) -> VehicleStatus | None:
        raise NotSupportedError("lock")

    async def unlock(self, vehicle_id: str) -> VehicleStatus | None:
        raise NotSupportedError("unlock")

    async def open_tailgate(self, vehicle_id: str) -> VehicleStatus | None:
        raise NotSupportedError("open_tailgate")

    async def set_climate(self, vehicle_id: str, request: ClimateRequest) -> VehicleStatus | None:
        raise NotSupportedError("set_climate")

    async def defrost(self, vehicle_id: str) -> VehicleStatus | None:
        raise NotSupportedError("defrost")

    async def set_seat_heating(self, vehicle_id: str, seat: Seat, level: int) -> VehicleStatus | None:
        raise NotSupportedError("set_seat_heating")

    async def set_steering_wheel_heating(self, vehicle_id: str, on: bool) -> VehicleStatus | None:
        raise NotSupportedError("set_steering_wheel_heating")

    async def set_rear_window_heating(self, vehicle_id: str, on: bool) -> VehicleStatus | None:
        raise NotSupportedError("set_rear_window_heating")

    # ---- vehicle-side timers (Feature.CLIMATE_SCHEDULE) -------------------
    async def list_schedules(self, vehicle_id: str) -> list[Schedule]:
        raise NotSupportedError("list_schedules")

    async def set_schedule(self, vehicle_id: str, schedule: Schedule) -> None:
        raise NotSupportedError("set_schedule")

    async def delete_schedule(self, vehicle_id: str, schedule_id: str) -> None:
        raise NotSupportedError("delete_schedule")
