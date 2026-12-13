"""License information of Wattfish and the third-party code it bundles.

Third-party licenses are collected at build time into ``LICENSES/<name>/``
(license files + ``info.json``, see tools/collect_licenses.py) inside the
vendor directory. All ``LICENSES`` folders found on ``sys.path`` are listed,
so this also works in the source tree and the host tests.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from wattfish import __version__

_OWN_LICENSE_CANDIDATES = (
    Path("/usr/share/licenses/wattfish/LICENSE"),
    Path(__file__).resolve().parents[2] / "LICENSE",   # source tree
)


_OSM_TEXT = """\
The map on the position page comes from OpenStreetMap.

Map data © OpenStreetMap contributors, available under the Open Database \
License (ODbL) 1.0.

Copyright and license: https://www.openstreetmap.org/copyright
License text: https://opendatacommons.org/licenses/odbl/1-0/

The map is not part of Wattfish. It is loaded from the servers of the \
OpenStreetMap Foundation while the map is open. It can be switched off in \
the settings."""


def _read_text(files: list[Path]) -> str:
    """Join license files to one text; unreadable files are skipped.

    Args:
        files: Files in the order they are shown.

    Returns:
        The text; with several files each part starts with its file name.
    """
    parts = []
    for f in files:
        try:
            body = f.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        parts.append(body if len(files) == 1 else f"── {f.name} ──\n\n{body}")
    return "\n\n".join(parts)


def third_party(search_path: list[str] | None = None) -> list[dict[str, Any]]:
    """Collect the licenses of the bundled libraries.

    Args:
        search_path: Directories whose ``LICENSES`` folder is read; None =
            ``sys.path``. If a package appears twice, the first one counts.

    Returns:
        Content of each ``info.json`` plus ``text``, sorted by name.
    """
    seen: dict[str, dict[str, Any]] = {}
    for entry in search_path if search_path is not None else sys.path:
        base = Path(entry or ".") / "LICENSES"
        if not base.is_dir():
            continue
        for info_file in sorted(base.glob("*/info.json")):
            try:
                info = json.loads(info_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            files = [info_file.parent / name for name in info.get("files", [])]
            info["text"] = _read_text(files)
            seen.setdefault(info["name"].lower(), info)
    return sorted(seen.values(), key=lambda i: i["name"].lower())


def own() -> dict[str, Any]:
    """Return the license entry of Wattfish itself, same form as the others."""
    path = next((p for p in _OWN_LICENSE_CANDIDATES if p.is_file()), None)
    return {
        "name": "Wattfish",
        "version": __version__,
        "license": "MIT",
        "url": "",
        "text": _read_text([path]) if path else "",
    }


def map_data() -> dict[str, Any]:
    """Return the entry of the map data, same form as the others.

    The data is loaded at runtime and not bundled, so there is no version and
    the text refers to the license instead of containing it.
    """
    return {
        "name": "OpenStreetMap",
        "version": "",
        "license": "ODbL-1.0",
        "url": "https://www.openstreetmap.org/copyright",
        "text": _OSM_TEXT,
    }


def all_licenses() -> list[dict[str, Any]]:
    """Return all entries for the Licenses page: Wattfish, map data, libraries."""
    return [own(), map_data(), *third_party()]
