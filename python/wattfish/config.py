"""App configuration (provider, login data, selected vehicle).

Stored as JSON with mode 0600 in the Sailjail config directory
``~/.config/<OrganizationName>/<ApplicationName>/``.
"""

from __future__ import annotations

import logging
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from wattfish.storage import DamagedFileError, read_json, write_json

LOG = logging.getLogger(__name__)

ORGANIZATION = "org.wattfish"
APPLICATION = "wattfish"


def config_dir() -> Path:
    """Return the configuration directory.

    ``WATTFISH_CONFIG_DIR`` (tests) or ``XDG_CONFIG_HOME`` change the default.
    """
    override = os.environ.get("WATTFISH_CONFIG_DIR")
    if override:
        return Path(override)
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / ORGANIZATION / APPLICATION


@dataclass
class AppConfig:
    """Login data and selected vehicle.

    Attributes:
        provider: Registry id of the provider, "" = not logged in.
        settings: Values of the login form incl. the password.
        vehicle_id: Id of the selected vehicle, "" = none selected.
    """

    provider: str = ""
    settings: dict[str, Any] = field(default_factory=dict)
    vehicle_id: str = ""

    @property
    def is_complete(self) -> bool:
        """True if there is login data; a vehicle may still have to be selected."""
        return bool(self.provider and self.settings)


def _read_or_empty(path: Path) -> dict[str, Any]:
    """Read a file the app can do without.

    Args:
        path: JSON file.

    Returns:
        Its content; empty if the file is missing or damaged.
    """
    try:
        return read_json(path) or {}
    except DamagedFileError as exc:
        LOG.warning("ignoring damaged file %s", exc)
        return {}


class ConfigStore:
    """Reads and writes the configuration files of the app."""

    def __init__(self, directory: Path | None = None) -> None:
        """Use ``directory`` as storage; nothing is read or created yet.

        Args:
            directory: Configuration directory; None = :func:`config_dir`.
        """
        self.directory = directory or config_dir()
        self.path = self.directory / "config.json"

    def load(self) -> AppConfig:
        """Read the configuration.

        Returns:
            The stored values; an empty config if the file is missing or damaged.
        """
        data = _read_or_empty(self.path)
        provider = data.get("provider", "")
        settings = data.get("settings", {})
        vehicle_id = data.get("vehicle_id", "")
        if not (isinstance(provider, str) and isinstance(settings, dict)
                and isinstance(vehicle_id, str)):
            LOG.warning("ignoring invalid values in %s", self.path.name)
            return AppConfig()
        return AppConfig(provider=provider, settings=settings, vehicle_id=vehicle_id)

    def save(self, config: AppConfig) -> None:
        """Write the configuration (atomic, file mode 0600, directory 0700).

        Args:
            config: Values to store incl. the password.
        """
        self.directory.mkdir(parents=True, exist_ok=True)
        os.chmod(self.directory, 0o700)
        write_json(self.path, asdict(config))

    def clear(self) -> None:
        """Delete the login data; code, timers and preferences are kept."""
        self.path.unlink(missing_ok=True)

    @property
    def schedules_path(self) -> Path:
        """Path of the file with the timers."""
        return self.directory / "schedules.json"

    # ---- app preferences (kept on logout, unlike config.json) ---------------
    @property
    def preferences_path(self) -> Path:
        """Path of the file with the preferences."""
        return self.directory / "preferences.json"

    def load_preferences(self) -> dict[str, Any]:
        """Read the preferences.

        Returns:
            Dict with ``api_log`` (bool, default False) and ``show_map`` (bool,
            default True); defaults if the file is missing or damaged.
        """
        data = _read_or_empty(self.preferences_path)
        return {
            "api_log": bool(data.get("api_log", False)),
            "show_map": bool(data.get("show_map", True)),
        }

    def save_preferences(self, **changes: Any) -> dict[str, Any]:
        """Change some preferences and keep the others.

        Args:
            changes: New values by name, e.g. ``api_log=True``.

        Returns:
            All preferences after the change.
        """
        prefs = {**self.load_preferences(), **changes}
        write_json(self.preferences_path, prefs)
        return prefs
