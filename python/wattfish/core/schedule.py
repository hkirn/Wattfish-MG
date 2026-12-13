"""Timers (e.g. pre-heating) — data model and execution interface.

Version 1 only ships the model, the JSON store and the headless runner
(``wattfish-cli run-schedule <id>``). The UI page and the concrete
:class:`ScheduleBackend` implementations follow later:

* ``ProviderScheduleBackend`` — hands the timer to the vehicle/cloud when the
  provider reports ``Feature.CLIMATE_SCHEDULE`` (most reliable).
* ``DeviceScheduleBackend`` — a systemd user timer (or Sailfish ``timed``)
  on the phone that calls ``wattfish-cli run-schedule <id>``.
"""

from __future__ import annotations

import abc
import datetime as dt
import json
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .commands import Command, command_from_dict

if TYPE_CHECKING:
    from collections.abc import Iterable

WEEKDAYS_ALL = (0, 1, 2, 3, 4, 5, 6)  # Monday = 0, like datetime.weekday()


@dataclass
class Schedule:
    """A timer: commands that run at a time of day on selected weekdays.

    Attributes:
        vehicle_id: Vehicle the commands are sent to.
        time: Local time of day as "HH:MM".
        commands: Commands to run, in this order.
        weekdays: Days as in ``datetime.weekday()``, 0 = Monday; empty = once.
        enabled: Disabled timers are stored but do not run.
        name: Name shown to the user, may be empty.
        id: Unique id, generated if not given.
        last_run: Time of the last run in epoch seconds, None = never.
        last_result: "ok" or the error code of the last run, None = never.
    """

    vehicle_id: str
    time: str                                   # "HH:MM", local time
    commands: list[Command] = field(default_factory=list)
    weekdays: tuple[int, ...] = WEEKDAYS_ALL    # empty = once, at next occurrence
    enabled: bool = True
    name: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    last_run: int | None = None                 # epoch seconds
    last_result: str | None = None              # "ok" or error code

    def __post_init__(self) -> None:
        """Check the values and bring ``weekdays`` into a sorted, unique form.

        Raises:
            ValueError: ``time`` is invalid or a command opens the vehicle.
        """
        dt.time.fromisoformat(self.time)  # validate
        unsafe = [c.type for c in self.commands if c.security_relevant]
        if unsafe:
            raise ValueError(f"security relevant commands not allowed in timers: {unsafe}")
        self.weekdays = tuple(sorted(set(self.weekdays)))

    def next_run(self, now: dt.datetime | None = None) -> dt.datetime | None:
        """Calculate when the timer fires next.

        Args:
            now: Reference time (naive, local); None = current time.

        Returns:
            Naive local time strictly after ``now``, None if the timer is disabled.
        """
        if not self.enabled:
            return None
        now = now or dt.datetime.now()
        at = dt.time.fromisoformat(self.time)
        for offset in range(8):
            day = (now + dt.timedelta(days=offset)).date()
            candidate = dt.datetime.combine(day, at)
            if candidate <= now:
                continue
            if not self.weekdays or day.weekday() in self.weekdays:
                return candidate
        return None

    def to_dict(self) -> dict[str, Any]:
        """Serialise the timer, the reverse of :meth:`from_dict`.

        Returns:
            JSON-compatible dict incl. the serialised commands.
        """
        return {
            "id": self.id,
            "name": self.name,
            "vehicle_id": self.vehicle_id,
            "time": self.time,
            "weekdays": list(self.weekdays),
            "enabled": self.enabled,
            "commands": [c.to_dict() for c in self.commands],
            "last_run": self.last_run,
            "last_result": self.last_result,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Schedule:
        """Create a timer from its serialised form.

        Args:
            data: Dict as returned by :meth:`to_dict`; ``vehicle_id`` and ``time``
                are required. Not modified.

        Returns:
            The timer.

        Raises:
            ValueError: A value or command is invalid.
            TypeError: A required field is missing or a field is unknown.
        """
        data = dict(data)
        data["commands"] = [command_from_dict(c) for c in data.get("commands", [])]
        data["weekdays"] = tuple(data.get("weekdays", WEEKDAYS_ALL))
        return cls(**data)


class ScheduleStore:
    """Persists schedules as JSON next to the app configuration."""

    def __init__(self, path: Path) -> None:
        """Use ``path`` as storage; nothing is read or created yet.

        Args:
            path: JSON file with the timers, see ``ConfigStore.schedules_path``.
        """
        self.path = path

    def load(self) -> list[Schedule]:
        """Read all timers.

        Returns:
            The stored timers, empty if the file does not exist.

        Raises:
            ValueError: The file is no valid JSON or contains invalid timers.
        """
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        return [Schedule.from_dict(s) for s in raw.get("schedules", [])]

    def save(self, schedules: Iterable[Schedule]) -> None:
        """Replace all stored timers (atomic, file mode 0600).

        Args:
            schedules: The complete new list.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"schedules": [s.to_dict() for s in schedules]}, indent=2),
            encoding="utf-8",
        )
        os.chmod(tmp, 0o600)
        tmp.replace(self.path)

    def get(self, schedule_id: str) -> Schedule | None:
        """Find one timer.

        Args:
            schedule_id: ``Schedule.id`` of the timer.

        Returns:
            The timer, or None if there is none with this id.
        """
        return next((s for s in self.load() if s.id == schedule_id), None)

    def upsert(self, schedule: Schedule) -> None:
        """Add a timer or replace the one with the same id.

        Args:
            schedule: Timer to store.
        """
        items = [s for s in self.load() if s.id != schedule.id]
        items.append(schedule)
        self.save(items)

    def delete(self, schedule_id: str) -> None:
        """Delete a timer; unknown ids are ignored.

        Args:
            schedule_id: ``Schedule.id`` of the timer.
        """
        self.save(s for s in self.load() if s.id != schedule_id)


class ScheduleBackend(abc.ABC):
    """Makes sure a stored schedule actually fires (vehicle- or device-side)."""

    @abc.abstractmethod
    async def install(self, schedule: Schedule) -> None:
        """Set up the trigger of a timer.

        Args:
            schedule: Enabled timer to install.
        """

    @abc.abstractmethod
    async def remove(self, schedule_id: str) -> None:
        """Remove the trigger of a timer.

        Args:
            schedule_id: ``Schedule.id`` of the timer.
        """

    async def update(self, schedule: Schedule) -> None:
        """Apply a changed timer: remove it and install it again if enabled.

        Args:
            schedule: Timer with its new values.
        """
        await self.remove(schedule.id)
        if schedule.enabled:
            await self.install(schedule)
