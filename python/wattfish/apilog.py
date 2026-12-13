"""Optional log of the communication with the vehicle library.

When enabled (Settings or ``wattfish-cli log on``), providers write every
call into their vehicle library and what comes back (result or exception) to
``~/.local/share/org.wattfish/wattfish/wattfish.log`` – the app's private data
directory inside the Sailjail sandbox. Off by default.

Personal data is removed before writing (tokens, account names, VIN,
e-mail addresses, GPS position). The filter works on known field names and on
VIN / e-mail patterns, so it also catches values in parameters and messages.
"""

from __future__ import annotations

import dataclasses
import enum
import json
import logging
import logging.handlers
import os
import re
import traceback
from pathlib import Path
from typing import Any

from wattfish.config import APPLICATION, ORGANIZATION

LOGGER_NAME = "wattfish.api"
FILE_NAME = "wattfish.log"
MAX_BYTES = 1_000_000
BACKUP_COUNT = 2          # wattfish.log + .1 + .2 = at most ~3 MB

_log = logging.getLogger(LOGGER_NAME)
_log.propagate = False    # never end up in the journal / console
_log.setLevel(logging.INFO)
_handler: logging.Handler | None = None

# ---- redaction ------------------------------------------------------------
_SECRET_KEYS = {
    "access_token", "refresh_token", "token", "jti", "password", "authorization",
    "oauth_id", "user_id", "subscriberid", "subaccountid", "deviceid", "avatar",
}
_PERSON_KEYS = {"account", "useraccount", "user_name", "username", "email"}
_POSITION_KEYS = {"latitude", "longitude"}
_VIN_RE = re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")


def _mask_vin(match: re.Match[str]) -> str:
    """Shorten a VIN to its first and last three characters.

    Args:
        match: Match of ``_VIN_RE``.

    Returns:
        Replacement text, e.g. "ABC…123".
    """
    vin = match.group(0)
    return f"{vin[:3]}…{vin[-3:]}"


def _redact_text(text: str) -> str:
    """Remove e-mail addresses and VINs from a text.

    Args:
        text: Any text, e.g. an error message.

    Returns:
        The text with placeholders.
    """
    text = _EMAIL_RE.sub("<e-mail>", text)
    return _VIN_RE.sub(_mask_vin, text)


def redact(value: Any) -> Any:
    """Copy of ``value`` (JSON-like data) with personal data removed.

    Args:
        value: Data as returned by :func:`to_data`; not modified.

    Returns:
        Same structure; secrets, account names and positions are recognised by
        their key, VINs and e-mail addresses in any text.
    """
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            k = str(key).lower()
            if item is None:
                out[key] = None
            elif k in _SECRET_KEYS:
                out[key] = "***"
            elif k in _PERSON_KEYS:
                out[key] = "<user>"
            elif k in _POSITION_KEYS:
                out[key] = "<removed>"
            else:
                out[key] = redact(item)
        return out
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return _redact_text(value)
    return value


def to_data(value: Any) -> Any:
    """Turn library objects (dataclasses, enums, bytes …) into JSON-like data.

    Args:
        value: Parameter or result of a library call.

    Returns:
        Nested dicts, lists and simple values. Nothing is redacted yet.
    """
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: to_data(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, enum.Enum):
        return value.name
    if isinstance(value, dict):
        return {str(k): to_data(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_data(v) for v in value]
    if isinstance(value, bytes):
        return value.hex()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _dump(value: Any) -> str:
    """Format a value for the log, without personal data.

    Args:
        value: Parameter or result of a library call.

    Returns:
        Compact JSON in one line.
    """
    return json.dumps(redact(to_data(value)), ensure_ascii=False, separators=(",", ":"))


# ---- file handling ----------------------------------------------------------
def log_dir() -> Path:
    """Return the folder of the log.

    ``WATTFISH_DATA_DIR`` (tests) or ``XDG_DATA_HOME`` change the default.
    """
    override = os.environ.get("WATTFISH_DATA_DIR")
    if override:
        return Path(override)
    base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / ORGANIZATION / APPLICATION


def log_path() -> Path:
    """Return the path of the current log file."""
    return log_dir() / FILE_NAME


def is_enabled() -> bool:
    """Tell whether the log is being written."""
    return _handler is not None


def configure(enabled: bool) -> None:
    """Switch the file log on or off (idempotent).

    Args:
        enabled: True = write the log, False = stop and close the file.
    """
    global _handler  # noqa: PLW0603
    if enabled and _handler is None:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        handler = logging.handlers.RotatingFileHandler(
            path, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        _log.addHandler(handler)
        _handler = handler
        os.chmod(path, 0o600)
        _log.info("=== log enabled (pid %d) ===", os.getpid())
    elif not enabled and _handler is not None:
        _log.info("=== log disabled ===")
        _log.removeHandler(_handler)
        _handler.close()
        _handler = None


def clear() -> None:
    """Delete the log files (keeps logging on if it is enabled)."""
    was_enabled = is_enabled()
    configure(False)
    for path in [log_path(), *(log_path().with_name(f"{FILE_NAME}.{i}") for i in range(1, BACKUP_COUNT + 1))]:
        path.unlink(missing_ok=True)
    if was_enabled:
        configure(True)


def status() -> dict[str, Any]:
    """Describe the log for the settings page and the CLI.

    Returns:
        Dict with ``enabled``, ``path`` and ``size`` (bytes, all files).
    """
    path = log_path()
    size = sum(
        p.stat().st_size
        for p in [path, *(path.with_name(f"{FILE_NAME}.{i}") for i in range(1, BACKUP_COUNT + 1))]
        if p.exists()
    )
    return {"enabled": is_enabled(), "path": str(path), "size": size}


# ---- entries ----------------------------------------------------------------
def call(provider: str, name: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    """Log a call into the library; does nothing if the log is off.

    Args:
        provider: Provider id, e.g. "saic".
        name: Name of the library method.
        args: Positional arguments of the call.
        kwargs: Keyword arguments of the call.
    """
    if _handler is not None:
        params = [_dump(a) for a in args] + [f"{k}={_dump(v)}" for k, v in kwargs.items()]
        _log.info("%s → %s(%s)", provider, name, ", ".join(params))


def result(provider: str, name: str, value: Any) -> None:
    """Log the result of a library call; does nothing if the log is off.

    Args:
        provider: Provider id, e.g. "saic".
        name: Name of the library method.
        value: What the method returned.
    """
    if _handler is not None:
        _log.info("%s ← %s: %s", provider, name, _dump(value))


MAX_CAUSES = 5
MAX_TEXT = 500


def _location(exc: BaseException) -> str:
    """Where ``exc`` was raised: innermost frame as ``file:line in function``.

    Args:
        exc: Exception that was raised.

    Returns:
        Text starting with " at ", or "" without traceback.
    """
    frames = traceback.extract_tb(exc.__traceback__) if exc.__traceback__ else []
    if not frames:
        return ""
    frame = frames[-1]
    return f" at {Path(frame.filename).name}:{frame.lineno} in {frame.name}"


def _describe(exc: BaseException) -> str:
    """Format type and message of an exception, redacted and shortened.

    Args:
        exc: Exception to describe.

    Returns:
        "Type: message" with at most ``MAX_TEXT`` characters of message.
    """
    text = _redact_text(str(exc))
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT] + "…"
    return f"{type(exc).__name__}: {text}"


def error(provider: str, name: str, exc: BaseException) -> None:
    """Log a failed library call including its cause chain.

    Libraries often wrap the real problem (e.g. saic_ismart_client_ng turns
    any unexpected exception into "failed unexpectedly", return code 500), so
    every chained cause is written with type, message and the place where it
    was raised.

    Args:
        provider: Provider id, e.g. "saic".
        name: Name of the library method.
        exc: Exception the method raised.
    """
    if _handler is None:
        return
    details = {k: getattr(exc, k) for k in ("return_code", "saic_message") if hasattr(exc, k)}
    _log.info("%s ✗ %s: %s %s", provider, name, _describe(exc), _dump(details) if details else "")
    seen = {id(exc)}
    cause = exc.__cause__ or exc.__context__
    for _ in range(MAX_CAUSES):
        if cause is None or id(cause) in seen:
            break
        seen.add(id(cause))
        _log.info("%s   caused by %s%s", provider, _describe(cause), _location(cause))
        cause = cause.__cause__ or cause.__context__
