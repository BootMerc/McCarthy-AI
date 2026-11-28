"""Architecture boundary (ADR-0013): the ML engine never imports the web stack."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import mccarthy_ml

PACKAGE_DIR = Path(mccarthy_ml.__file__).resolve().parent
FORBIDDEN_ROOTS = frozenset(
    {
        "mccarthy_api",
        "fastapi",
        "starlette",
        "uvicorn",
        "sqlalchemy",
        "alembic",
        "celery",
        "kombu",
        "redis",
        "psycopg",
    }
)


def imported_roots(source: str) -> set[str]:
    """Top-level module names imported by a piece of Python source (relative imports ignored)."""
    roots: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_the_scanner_detects_forbidden_imports() -> None:
    sample = (
        "import fastapi\nfrom sqlalchemy.orm import Session\nfrom . import sibling\nimport json\n"
    )
    assert imported_roots(sample) == {"fastapi", "sqlalchemy", "json"}


def test_package_sources_do_not_import_the_web_stack() -> None:
    offenders: dict[str, set[str]] = {}
    for path in sorted(PACKAGE_DIR.rglob("*.py")):
        found = imported_roots(path.read_text(encoding="utf-8")) & FORBIDDEN_ROOTS
        if found:
            offenders[path.relative_to(PACKAGE_DIR).as_posix()] = found
    assert not offenders, f"mccarthy_ml must stay free of web-stack imports: {offenders}"


def test_importing_the_package_loads_no_web_stack_modules() -> None:
    code = (
        "import sys, mccarthy_ml\n"
        f"bad = sorted(m for m in sys.modules if m.split('.')[0] in {sorted(FORBIDDEN_ROOTS)!r})\n"
        "print(','.join(bad))\n"
        "sys.exit(1 if bad else 0)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, f"web-stack modules loaded by import: {result.stdout}"
