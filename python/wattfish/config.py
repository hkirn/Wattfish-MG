"""App configuration (provider, login data without password, selected vehicle).

Stored as JSON with mode 0600 in the Sailjail config directory
``~/.config/<OrganizationName>/<ApplicationName>/``. Passwords never go into
these files, see ``wattfish.secretstore``. The only exception is
``cli-login.json``, which exists while the user allows the command line.
"""

from __future__ import annotations

import logging
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from wattfish import obscure
from wattfish.storage import DamagedFileError, read_json, write_json

LOG = logging.getLogger(__name__)

ORGANIZATION = "org.wattfish"
APPLICATION = "wattfish"
#: Format of config.json; files without it (up to 0.5.1) contain the password
CONFIG_VERSION = 2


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
    """Login data without secrets and selected vehicle.

    Attributes:
        provider: Registry id of the provider, "" = not logged in.
        settings: Values of the login form without passwords.
        vehicle_id: Id of the selected vehicle, "" = none selected.
        has_password: The login also needs a password, which is not in here.
        password_id: Id of the matching entry in the protected storage, "" =
            the password is not stored, the user has to enter it.
    """

    provider: str = ""
    settings: dict[str, Any] = field(default_factory=dict)
    vehicle_id: str = ""
    has_password: bool = False
    password_id: str = ""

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
            The stored values; an empty config if the file is missing, damaged or
            in the old format with the password (see :meth:`remove_outdated`).
        """
        data = _read_or_empty(self.path)
        if data.get("version") != CONFIG_VERSION:
            return AppConfig()
        provider = data.get("provider", "")
        settings = data.get("settings", {})
        vehicle_id = data.get("vehicle_id", "")
        if not (isinstance(provider, str) and isinstance(settings, dict)
                and isinstance(vehicle_id, str)):
            LOG.warning("ignoring invalid values in %s", self.path.name)
            return AppConfig()
        return AppConfig(provider=provider, settings=settings, vehicle_id=vehicle_id,
                         has_password=bool(data.get("has_password")),
                         password_id=str(data.get("password_id") or ""))

    def remove_outdated(self) -> bool:
        """Delete a configuration of an older version, which contains the password.

        Nothing is taken over, the user logs in again. A damaged file goes as
        well: it is of no use and may contain the password, too.

        Returns:
            True if there was one.
        """
        if not self.path.exists() or _read_or_empty(self.path).get("version") == CONFIG_VERSION:
            return False
        self.path.with_suffix(".tmp").unlink(missing_ok=True)  # interrupted write
        self.path.unlink(missing_ok=True)
        return True

    def save(self, config: AppConfig) -> None:
        """Write the configuration (atomic, file mode 0600, directory 0700).

        Args:
            config: Values to store; its settings must not contain passwords.
        """
        self.directory.mkdir(parents=True, exist_ok=True)
        os.chmod(self.directory, 0o700)
        write_json(self.path, {"version": CONFIG_VERSION, **asdict(config)})

    def clear(self) -> None:
        """Delete the login data; code, timers and preferences are kept."""
        self.clear_cli_password()
        self.path.unlink(missing_ok=True)

    # ---- password for the command line (only if the user allows it) ----------
    @property
    def cli_path(self) -> Path:
        """Path of the file with the weakly encrypted password for the command line."""
        return self.directory / "cli-login.json"

    def cli_allowed(self) -> bool:
        """True if the user allowed the command line, i.e. the file exists."""
        return self.cli_path.exists()

    def load_cli_password(self) -> dict[str, Any] | None:
        """Read the password fields of the login for the command line.

        Returns:
            Values by field key, None if not allowed or the file is damaged.
        """
        data = _read_or_empty(self.cli_path).get("data")
        if not isinstance(data, str):
            return None
        try:
            return obscure.decode(data)
        except ValueError:
            LOG.warning("ignoring damaged file %s", self.cli_path.name)
            return None

    def save_cli_password(self, values: dict[str, Any]) -> None:
        """Store the password for the command line and so allow it.

        The encryption is WEAK, see ``wattfish.obscure`` (file mode 0600).

        Args:
            values: Password fields of the login by field key.
        """
        write_json(self.cli_path, {"data": obscure.encode(values)})

    def clear_cli_password(self) -> None:
        """Delete the password for the command line, which is then not allowed."""
        self.cli_path.with_suffix(".tmp").unlink(missing_ok=True)  # interrupted write
        self.cli_path.unlink(missing_ok=True)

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
