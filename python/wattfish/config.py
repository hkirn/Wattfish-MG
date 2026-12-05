"""App configuration (provider, login data, selected vehicle).

Stored as JSON with mode 0600 in the Sailjail config directory
``~/.config/<OrganizationName>/<ApplicationName>/``.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ORGANIZATION = "org.wattfish"
APPLICATION = "wattfish"
# Configuration directory of the app before it was renamed (MG4App <= 0.2.0)
LEGACY_DIR = ("org.mg4app", "mg4app")


def config_dir() -> Path:
    override = os.environ.get("WATTFISH_CONFIG_DIR")
    if override:
        return Path(override)
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / ORGANIZATION / APPLICATION


def migrate_legacy_config(target: Path | None = None) -> list[str]:
    """Copy config.json/security.json/schedules.json from the MG4App directory.

    Only files missing in the new directory are copied; the old directory is
    left untouched. Returns the names of the copied files. The sandboxed app
    usually cannot see the old directory, so ``wattfish-cli migrate`` (run by
    deploy.sh) does this outside the sandbox.
    """
    target = target or config_dir()
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    legacy = base.joinpath(*LEGACY_DIR)
    copied: list[str] = []
    if not legacy.is_dir():
        return copied
    for name in ("config.json", "security.json", "schedules.json"):
        src, dst = legacy / name, target / name
        if src.is_file() and not dst.exists():
            target.mkdir(parents=True, exist_ok=True)
            os.chmod(target, 0o700)
            shutil.copy2(src, dst)
            os.chmod(dst, 0o600)
            copied.append(name)
    return copied


@dataclass
class AppConfig:
    provider: str = ""
    settings: dict[str, Any] = field(default_factory=dict)
    vehicle_id: str = ""

    @property
    def is_complete(self) -> bool:
        return bool(self.provider and self.settings)


class ConfigStore:
    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or config_dir()
        self.path = self.directory / "config.json"

    def load(self) -> AppConfig:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return AppConfig()
        return AppConfig(
            provider=data.get("provider", ""),
            settings=dict(data.get("settings", {})),
            vehicle_id=data.get("vehicle_id", ""),
        )

    def save(self, config: AppConfig) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        os.chmod(self.directory, 0o700)
        tmp = self.path.with_suffix(".tmp")
        # create with restrictive mode before writing the password into it
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(asdict(config), fh, indent=2)
        tmp.replace(self.path)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)

    @property
    def schedules_path(self) -> Path:
        return self.directory / "schedules.json"

    # ---- app preferences (kept on logout, unlike config.json) ---------------
    @property
    def preferences_path(self) -> Path:
        return self.directory / "preferences.json"

    def load_preferences(self) -> dict[str, Any]:
        try:
            data = json.loads(self.preferences_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            data = {}
        return {"api_log": bool(data.get("api_log", False))}

    def save_preferences(self, **changes: Any) -> dict[str, Any]:
        prefs = {**self.load_preferences(), **changes}
        self.directory.mkdir(parents=True, exist_ok=True)
        tmp = self.preferences_path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(prefs, fh, indent=2)
        tmp.replace(self.preferences_path)
        return prefs
