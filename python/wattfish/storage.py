"""Reading and writing the app's small JSON files.

All of them live in the private configuration directory. Writing is atomic and
synced to the disk, so that neither a crash nor an empty battery leaves a half
written file behind.
"""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path


class DamagedFileError(Exception):
    """The file exists but does not contain a JSON object."""


def read_json(path: Path) -> dict[str, Any] | None:
    """Read a JSON object.

    Args:
        path: File to read.

    Returns:
        Its content, or None if the file does not exist.

    Raises:
        DamagedFileError: The file cannot be read or is not a JSON object.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:  # ValueError: invalid JSON or encoding
        raise DamagedFileError(f"{path.name}: {exc}") from exc
    if not isinstance(data, dict):
        raise DamagedFileError(f"{path.name}: not a JSON object")
    return data


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write a JSON object (atomic, file mode 0600); creates the directory.

    Args:
        path: File to replace.
        data: Complete new content.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    # create with restrictive mode before writing private data into it
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.flush()
        os.fsync(fh.fileno())  # otherwise a power loss can leave an empty file
    tmp.replace(path)
