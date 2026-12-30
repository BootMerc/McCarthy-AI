"""The pickle family is banned in our code (ADR-0004): prove that the lint rule fires."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]

BANNED_STATEMENTS = [
    "import pickle",
    "import cloudpickle",
    "import joblib",
    "import dill",
    "import marshal",
    "import shelve",
    "from pickle import loads",
    "from joblib import load",
]


def run_ruff(source: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    """Lint a throwaway file with the repository's own ruff configuration."""
    candidate = tmp_path / "candidate.py"
    candidate.write_text(source + "\n", encoding="utf-8")
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--config",
            str(REPO_ROOT / "pyproject.toml"),
            "--no-cache",
            "--output-format",
            "concise",
            str(candidate),
        ],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("statement", BANNED_STATEMENTS)
def test_banned_imports_fail_the_lint(statement: str, tmp_path: Path) -> None:
    result = run_ruff(statement, tmp_path)
    assert result.returncode != 0, result.stdout
    assert "TID251" in result.stdout, result.stdout


def test_the_lint_accepts_clean_code(tmp_path: Path) -> None:
    result = run_ruff("import json\n\nprint(json.dumps({}))", tmp_path)
    assert result.returncode == 0, result.stdout


def test_inference_runtime_does_not_import_training_execution_paths() -> None:
    runtime_path = REPO_ROOT / "backend" / "mccarthy_api" / "deployments" / "inference_runtime.py"
    source = runtime_path.read_text(encoding="utf-8")

    assert "mccarthy_ml.training" not in source
    assert "mccarthy_api.tasks.training" not in source
    assert "mccarthy_api.training_router" not in source
