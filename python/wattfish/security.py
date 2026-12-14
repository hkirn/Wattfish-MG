"""Optional numeric security code protecting security relevant commands.

The code is stored only as salted PBKDF2 hash in ``security.json`` (mode
0600) next to the app configuration. Wrong attempts are rate limited: from
the 3rd failure on the code is locked for 30 s, doubling with every further
failure up to 15 min. A correct code resets the counter.

If the file is damaged, the app cannot know the code any more. Protected
commands are refused then (never silently allowed) until the user logs out and
in again, which proves that they know the password of the vehicle account.
"""

from __future__ import annotations

import hashlib
import hmac
import math
import secrets
import time
from typing import TYPE_CHECKING, Any

from wattfish.core.errors import ProviderError
from wattfish.storage import DamagedFileError, read_json, write_json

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
    """Base class of all errors concerning the security code."""

    code = "pin"


class PinRequiredError(PinError):
    """A code is set but none was entered."""

    code = "pin_required"


class PinWrongError(PinError):
    """The entered code is wrong."""

    code = "pin_wrong"


class PinInvalidError(PinError):
    """The new code does not have the required form."""

    code = "pin_invalid"


class PinDamagedError(PinError):
    """The stored code cannot be read; a new login resets it."""

    code = "pin_damaged"


class PinLockedError(PinError):
    """Too many wrong attempts; no code is accepted for a while."""

    code = "pin_locked"

    def __init__(self, seconds: int) -> None:
        """Create the error.

        Args:
            seconds: Remaining lock time, also available as ``seconds``.
        """
        super().__init__(str(seconds))
        self.seconds = seconds


def _hash(pin: str, salt: bytes, iterations: int) -> str:
    """Calculate the PBKDF2-SHA256 hash of a code.

    Args:
        pin: Code as entered.
        salt: Random salt stored with the hash.
        iterations: Number of PBKDF2 rounds.

    Returns:
        Hash as hex string.
    """
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, iterations).hex()


def validate(pin: str | None) -> str:
    """Check the form of a new code.

    Args:
        pin: Code to check.

    Returns:
        The unchanged code.

    Raises:
        PinInvalidError: The code is None or not 4-8 digits.
    """
    if pin is None or not (PIN_MIN <= len(pin) <= PIN_MAX) or not pin.isdigit():
        raise PinInvalidError(f"code must have {PIN_MIN}-{PIN_MAX} digits")
    return pin


class PinStore:
    """Stores and checks the security code incl. the lock after wrong attempts."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        """Use ``path`` as storage; nothing is read or created yet.

        Args:
            path: JSON file with the hash, normally ``security.json``.
            clock: Returns the current time in epoch seconds; replaced in tests.
        """
        self.path = path
        self.clock = clock

    # ---- persistence ------------------------------------------------------
    def _load(self) -> dict[str, Any]:
        """Read and check the file.

        Returns:
            Its content; empty (= no code set) if there is no file.

        Raises:
            PinDamagedError: The file exists but is not usable.
        """
        try:
            data = read_json(self.path)
        except DamagedFileError as exc:
            raise PinDamagedError(str(exc)) from exc
        if data is None:
            return {}
        iterations = data.get("iterations", ITERATIONS)
        try:
            valid = (
                bool(bytes.fromhex(data["salt"]))
                and bool(bytes.fromhex(data["hash"]))
                and isinstance(iterations, int) and iterations > 0
                and isinstance(data.get("failed", 0), int)
                and isinstance(data.get("locked_until", 0), (int, float))
            )
        except (KeyError, TypeError, ValueError):
            valid = False
        if not valid:
            raise PinDamagedError(f"{self.path.name}: invalid content")
        return data

    def _save(self, data: dict[str, Any]) -> None:
        """Write the file (atomic, mode 0600).

        Args:
            data: Complete new content.
        """
        write_json(self.path, data)

    # ---- state --------------------------------------------------------------
    def is_set(self) -> bool:
        """Tell whether a code is set; True as well if the file is damaged."""
        try:
            return bool(self._load())
        except PinDamagedError:
            return True

    def locked_seconds(self) -> int:
        """Return the remaining lock time in whole seconds, 0 = not locked."""
        try:
            remaining = self._load().get("locked_until", 0) - self.clock()
        except PinDamagedError:
            return 0
        return max(0, math.ceil(remaining))

    def status(self) -> dict[str, Any]:
        """Return ``pin_set`` and ``locked_seconds`` as a dict for QML."""
        return {"pin_set": self.is_set(), "locked_seconds": self.locked_seconds()}

    # ---- checks -------------------------------------------------------------
    def verify(self, pin: str | None) -> None:
        """Raise unless ``pin`` matches. No-op when no code is set.

        Args:
            pin: Code entered by the user, None or "" = none entered.

        Raises:
            PinLockedError: Too many wrong attempts, also for a correct code.
            PinRequiredError: No code was entered.
            PinWrongError: The code is wrong; the attempt is counted.
            PinDamagedError: The stored code cannot be read.
        """
        data = self._load()
        if not data:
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
        """Set or change the code; changing requires the current one.

        Args:
            new: New code, 4-8 digits.
            old: Current code; ignored if none is set.

        Raises:
            PinInvalidError: ``new`` does not have the required form.
            PinError: ``old`` was not accepted, see :meth:`verify`.
        """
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
        """Remove the code; does nothing if none is set.

        Args:
            old: Current code.

        Raises:
            PinError: ``old`` was not accepted, see :meth:`verify`.
        """
        if not self.is_set():
            return
        self.verify(old)
        self.path.unlink(missing_ok=True)

    def reset_if_damaged(self) -> bool:
        """Remove an unusable file; only call it after a successful login.

        Returns:
            True if there was a damaged file, i.e. no code is set any more.
        """
        try:
            self._load()
        except PinDamagedError:
            self.path.unlink(missing_ok=True)
            return True
        return False
