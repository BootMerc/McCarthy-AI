"""Release version metadata and tag validation."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
VERSION_CHECK = REPOSITORY_ROOT / "scripts" / "check_release_version.py"


def run_version_check(*args: str) -> subprocess.CompletedProcess[str]:
    """Run the repository's version validator using the active Python interpreter."""
    return subprocess.run(
        [sys.executable, str(VERSION_CHECK), *args],
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )


def test_release_version_metadata_is_synchronized() -> None:
    result = run_version_check()

    assert result.returncode == 0, result.stderr
    assert "0.9.0-beta" in result.stdout


def test_release_tag_must_match_canonical_version() -> None:
    result = run_version_check("--tag", "v0.9.0")

    assert result.returncode == 1
    assert "expected 'v0.9.0-beta'" in result.stderr


def test_beta_tag_is_accepted_when_it_matches_canonical_version() -> None:
    result = run_version_check("--tag", "v0.9.0-beta")

    assert result.returncode == 0, result.stderr
