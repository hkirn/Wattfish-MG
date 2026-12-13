#!/usr/bin/env python3
"""Copy saic_ismart_client_ng from the git submodule and backport it to 3.11.

The submodule (third_party/saic-python-client-ng) stays untouched; the
patched copy is written to <out-dir>/saic_ismart_client_ng.

Used by the RPM spec (%build) and by the host tests (python/tests/conftest.py).
The license goes to <out-dir>/LICENSES/saic-python-client-ng/.

Usage: build_saic.py <out-dir>
"""

import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SUBMODULE = ROOT / "third_party" / "saic-python-client-ng"
SRC = SUBMODULE / "src" / "saic_ismart_client_ng"
URL = "https://github.com/SAIC-iSmart-API/saic-python-client-ng"
PATCH = ROOT / "third_party" / "patches" / "py311_backport.py"


def main() -> int:
    """Copy, patch and license the library; output directory = first argument.

    Returns:
        Exit code: 1 = failed, 2 = wrong usage.
    """
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    if not (SRC / "__init__.py").is_file():
        print(
            f"{SRC} missing - run: git submodule update --init",
            file=sys.stderr,
        )
        return 1
    out = pathlib.Path(sys.argv[1]).resolve()
    target = out / "saic_ismart_client_ng"
    shutil.rmtree(target, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SRC, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if subprocess.call([sys.executable, str(PATCH), str(out)]) != 0:
        return 1
    pyproject = (SUBMODULE / "pyproject.toml").read_text(encoding="utf-8")
    version = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.M).group(1)
    return subprocess.call([
        sys.executable, str(ROOT / "tools" / "collect_licenses.py"), "add",
        str(out / "LICENSES"), "saic-python-client-ng", version, "MIT", URL,
        str(SUBMODULE / "LICENSE"),
    ])


if __name__ == "__main__":
    sys.exit(main())
