"""Optional numeric security code protecting security relevant commands.

The code is stored only as salted PBKDF2 hash in ``security.json`` (mode
0600) next to the app configuration. Wrong attempts are rate limited: from
the 3rd failure on the code is locked for 30 s, doubling with every further
failure up to 15 min. A correct code resets the counter.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import secrets
import time
from typing import TYPE_CHECKING, Any

from wattfish.core.errors import ProviderError

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

PIN_MIN = 4
PIN_MAX = 8
ITERATIONS = 100_000
FREE_ATTEMPTS = 2          # the 3rd failure starts the first lock
LOCK_BASE = 30.0
LOCK_MAX = 900.0


class PinError(ProviderError):
    code = "pin"


class PinRequiredError(PinError):
    code = "pin_required"


class PinWrongError(PinError):
    code = "pin_wrong"


class PinInvalidError(PinError):
    code = "pin_invalid"


class PinLockedError(PinError):
    code = "pin_locked"

    def __init__(self, seconds: int) -> None:
        super().__init__(str(seconds))
        self.seconds = seconds


def _hash(pin: str, salt: bytes, iterations: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, iterations).hex()


def validate(pin: str | None) -> str:
    if pin is None or not (PIN_MIN <= len(pin) <= PIN_MAX) or not pin.isdigit():
        raise PinInvalidError(f"code must have {PIN_MIN}-{PIN_MAX} digits")
    return pin


class PinStore:
    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self.path = path
        self.clock = clock

    # ---- persistence ------------------------------------------------------
    def _load(self) -> dict[str, Any]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def _save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        tmp.replace(self.path)

    # ---- state --------------------------------------------------------------
    def is_set(self) -> bool:
        return "hash" in self._load()

    def locked_seconds(self) -> int:
        remaining = self._load().get("locked_until", 0) - self.clock()
        return max(0, math.ceil(remaining))

    def status(self) -> dict[str, Any]:
        return {"pin_set": self.is_set(), "locked_seconds": self.locked_seconds()}

    # ---- checks -------------------------------------------------------------
    def verify(self, pin: str | None) -> None:
        """Raise unless ``pin`` matches. No-op when no code is set."""
        data = self._load()
        if "hash" not in data:
            return
        if (seconds := self.locked_seconds()) > 0:
            raise PinLockedError(seconds)
        if not pin:
            raise PinRequiredError("security code required")
        salt = bytes.fromhex(data["salt"])
        candidate = _hash(pin, salt, data.get("iterations", ITERATIONS))
        if hmac.compare_digest(candidate, data["hash"]):
            if data.get("failed") or data.get("locked_until"):
                data["failed"] = 0
                data["locked_until"] = 0
                self._save(data)
            return
        data["failed"] = data.get("failed", 0) + 1
        if data["failed"] > FREE_ATTEMPTS:
            lock = min(LOCK_MAX, LOCK_BASE * 2 ** (data["failed"] - FREE_ATTEMPTS - 1))
            data["locked_until"] = self.clock() + lock
            self._save(data)
            raise PinLockedError(math.ceil(lock))
        self._save(data)
        raise PinWrongError("wrong security code")

    # ---- changes --------------------------------------------------------------
    def set_pin(self, new: str, old: str | None = None) -> None:
        """Set or change the code; changing requires the current one."""
        validate(new)
        if self.is_set():
            self.verify(old)
        salt = secrets.token_bytes(16)
        self._save({
            "salt": salt.hex(),
            "iterations": ITERATIONS,
            "hash": _hash(new, salt, ITERATIONS),
            "failed": 0,
            "locked_until": 0,
        })

    def clear(self, old: str | None) -> None:
        if not self.is_set():
            return
        self.verify(old)
        self.path.unlink(missing_ok=True)
