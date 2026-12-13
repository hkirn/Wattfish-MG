"""Every function of the project has to be documented incl. its parameters."""

import ast
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
TESTS = ROOT / "python" / "tests"
PYTHON = [
    *(ROOT / "python" / "wattfish").rglob("*.py"),
    *TESTS.glob("*.py"),
    *(ROOT / "tools").glob("*.py"),
    *(ROOT / "third_party" / "patches").glob("*.py"),
]
QML = [p for p in (ROOT / "qml").rglob("*") if p.suffix in (".qml", ".js")]
QML_FUNCTION = re.compile(r"^[ \t]*function (\w+)\(([^)]*)\)", re.M)


def _python_problems(path):
    """Find undocumented functions and parameters of a Python file.

    In tests a description is enough: their parameters are pytest fixtures or
    those of the function they replace.

    Args:
        path: File to check.

    Returns:
        One text per problem.
    """
    problems = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        where = f"{path.relative_to(ROOT)}:{node.lineno} {node.name}"
        doc = ast.get_docstring(node)
        if not doc:
            problems.append(f"{where}: no docstring")
            continue
        if path.parent == TESTS:
            continue
        a = node.args
        params = [*a.posonlyargs, *a.args, *a.kwonlyargs, *filter(None, (a.vararg, a.kwarg))]
        problems += [
            f"{where}: parameter {p.arg} not described"
            for p in params
            if p.arg not in ("self", "cls") and not re.search(rf"^\s+{p.arg}: \S", doc, re.M)
        ]
    return problems


def _qml_problems(path):
    """Find named QML/JavaScript functions without a complete ``/** */`` comment.

    Args:
        path: File to check.

    Returns:
        One text per problem.
    """
    problems = []
    text = path.read_text(encoding="utf-8")
    for match in QML_FUNCTION.finditer(text):
        where = f"{path.relative_to(ROOT)}: {match.group(1)}"
        before = text[:match.start()].rstrip()
        comment = before[before.rfind("/**"):] if before.endswith("*/") and "/**" in before else ""
        if not comment:
            problems.append(f"{where}: no comment")
            continue
        params = [p.strip() for p in match.group(2).split(",") if p.strip()]
        problems += [
            f"{where}: parameter {p} not described"
            for p in params
            if not re.search(rf"@param \{{[^}}]+\}} {p} +\S", comment)
        ]
    return problems


def test_python_functions_are_documented():
    """All Python functions have a docstring that describes the parameters."""
    assert [p for path in sorted(PYTHON) for p in _python_problems(path)] == []


def test_qml_functions_are_documented():
    """All named QML functions have a comment that describes the parameters."""
    assert [p for path in sorted(QML) for p in _qml_problems(path)] == []
