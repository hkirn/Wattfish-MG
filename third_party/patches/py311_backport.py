#!/usr/bin/env python3
"""Backport saic_ismart_client_ng to Python 3.11 (Sailfish OS 5.x ships 3.11).

The library only uses PEP 695 type-parameter syntax (``def f[T: X](...)``),
which is a SyntaxError before Python 3.12. Since the module uses
``from __future__ import annotations``, ``T`` only appears inside string
annotations, so a module level ``TypeVar`` is a faithful replacement.

Usage: py311_backport.py <vendor-dir>
"""

import ast
import pathlib
import re
import sys

PEP695_DEF = re.compile(r"def (\w+)\[T: \w+\]\(")
TYPEVAR_LINE = 'T = TypeVar("T")  # mg4app: Python 3.11 backport of PEP 695 generics\n'


def patch_file(path: pathlib.Path) -> bool:
    """Replace the PEP 695 generics of one file, if it has any.

    Args:
        path: Python file, changed in place.

    Returns:
        True if the file was changed.
    """
    src = path.read_text(encoding="utf-8")
    if not PEP695_DEF.search(src):
        return False
    src = PEP695_DEF.sub(r"def \1(", src)
    # Insert the TypeVar right after the first top-level "if TYPE_CHECKING:" block
    # is not needed; simplest robust place: after the "from __future__" import.
    marker = "from __future__ import annotations\n"
    if marker not in src:
        raise SystemExit(f"{path}: unexpected layout, no __future__ import")
    src = src.replace(marker, marker + "\nfrom typing import TypeVar\n\n" + TYPEVAR_LINE, 1)
    path.write_text(src, encoding="utf-8")
    return True


def main() -> int:
    """Patch the library in the directory given as first argument.

    Returns:
        Exit code: 1 = a file still is not valid Python 3.11.
    """
    root = pathlib.Path(sys.argv[1]) / "saic_ismart_client_ng"
    patched = [p for p in sorted(root.rglob("*.py")) if patch_file(p)]
    for p in patched:
        print(f"patched {p}")
    # Verify: everything must parse with the Python 3.11 grammar.
    failed = False
    for p in sorted(root.rglob("*.py")):
        try:
            ast.parse(p.read_text(encoding="utf-8"), filename=str(p), feature_version=(3, 11))
        except SyntaxError as exc:
            print(f"NOT 3.11 compatible: {p}: {exc}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
