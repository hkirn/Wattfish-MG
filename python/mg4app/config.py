"""App configuration (provider, login data, selected vehicle).

Stored as JSON with mode 0600 in the Sailjail config directory
``~/.config/<OrganizationName>/<ApplicationName>/``.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ORGANIZATION = "org.mg4app"
APPLICATION = "mg4app"


def config_dir() -> Path:
    override = os.environ.get("MG4APP_CONFIG_DIR")
    if override:
        return Path(override)
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / ORGANIZATION / APPLICATION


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
