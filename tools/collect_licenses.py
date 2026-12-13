#!/usr/bin/env python3
"""Collect license texts of bundled third-party code into LICENSES/<name>/.

Each package gets its license file(s) plus ``info.json`` with name, version,
SPDX license id and source URL. The app shows them under Settings -> Licenses.

  collect_licenses.py dist-info <vendor-dir>
      for every *.dist-info in <vendor-dir> (unpacked wheels)
  collect_licenses.py add <licenses-dir> <name> <version> <license> <url> <file>...
      for code that does not come as wheel (submodule, sdist)
"""

import email.parser
import json
import pathlib
import shutil
import sys

LICENSE_HINTS = ("LICEN", "COPYING", "NOTICE", "AUTHORS")


def write(target: pathlib.Path, info: dict, files: list[pathlib.Path]) -> None:
    """Write the license folder of one package, replacing an old one.

    Args:
        target: Folder to create, ``LICENSES/<name>``.
        info: ``name``, ``version``, ``license`` and ``url``; ``files`` is added.
        files: License files to copy.
    """
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for f in files:
        shutil.copy2(f, target / f.name)
    info["files"] = [f.name for f in files]
    (target / "info.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print(f"license: {info['name']} {info['version']} ({info['license']})")


def from_dist_info(vendor: pathlib.Path) -> int:
    """Collect the licenses of all unpacked wheels.

    Args:
        vendor: Directory with the packages and their ``*.dist-info``.

    Returns:
        Exit code: 1 = a package has no license file.
    """
    out = vendor / "LICENSES"
    for dist in sorted(vendor.glob("*.dist-info")):
        meta = email.parser.Parser().parsestr((dist / "METADATA").read_text(encoding="utf-8"))
        license_id = meta.get("License-Expression") or meta.get("License") or "unknown"
        project_urls = {}
        for entry in meta.get_all("Project-URL") or []:
            label, _, link = entry.partition(",")
            project_urls[label.strip().lower()] = link.strip()
        preferred = ("source", "source code", "repository", "homepage", "home")
        url = meta.get("Home-page") or next(
            (project_urls[k] for k in preferred if k in project_urls),
            next(iter(project_urls.values()), ""),
        )
        files = sorted(
            p for p in dist.rglob("*")
            if p.is_file() and any(h in p.name.upper() for h in LICENSE_HINTS)
        )
        if not files:
            print(f"ERROR: no license file in {dist.name}", file=sys.stderr)
            return 1
        write(out / meta["Name"].lower().replace("_", "-"),
              {"name": meta["Name"], "version": meta["Version"],
               "license": license_id.strip(), "url": url}, files)
    return 0


def add(args: list[str]) -> int:
    """Add the license of a package that is no wheel.

    Args:
        args: Output directory, name, version, license id, URL and one or
            more license files, in this order.

    Returns:
        Exit code: 1 = a license file is missing.
    """
    out, name, version, license_id, url, *files = args
    paths = [pathlib.Path(f) for f in files]
    missing = [str(p) for p in paths if not p.is_file()]
    if not paths or missing:
        print(f"ERROR: license files missing: {missing}", file=sys.stderr)
        return 1
    write(pathlib.Path(out) / name.lower(),
          {"name": name, "version": version, "license": license_id, "url": url}, paths)
    return 0


def main() -> int:
    """Run the mode given on the command line, see the module description.

    Returns:
        Exit code: 1 = failed, 2 = wrong usage.
    """
    if len(sys.argv) >= 3 and sys.argv[1] == "dist-info":
        return from_dist_info(pathlib.Path(sys.argv[2]))
    if len(sys.argv) >= 8 and sys.argv[1] == "add":
        return add(sys.argv[2:])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
