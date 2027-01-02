"""Validate that all release-facing project versions agree with VERSION."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import tomllib
from pathlib import Path

_VERSION_PATTERN = re.compile(
    r"(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<label>alpha|beta|rc)(?:\.(?P<serial>0|[1-9]\d*))?)?"
)


def python_distribution_version(version: str) -> str:
    """Translate the supported SemVer subset into its PEP 440 equivalent."""
    match = _VERSION_PATTERN.fullmatch(version)
    if match is None:
        raise ValueError(
            "VERSION must be MAJOR.MINOR.PATCH with an optional -alpha, -beta or -rc suffix"
        )

    release = f"{match['major']}.{match['minor']}.{match['patch']}"
    label = match["label"]
    if label is None:
        return release

    serial = match["serial"] or "0"
    suffix = {"alpha": "a", "beta": "b", "rc": "rc"}[label]
    return f"{release}{suffix}{serial}"


def _read_json(path: Path, errors: list[str]) -> dict[str, object] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"{path}: could not read JSON ({exc})")
        return None
    if not isinstance(value, dict):
        errors.append(f"{path}: expected a JSON object")
        return None
    return value


def _read_toml(path: Path, errors: list[str]) -> dict[str, object] | None:
    try:
        with path.open("rb") as stream:
            value = tomllib.load(stream)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        errors.append(f"{path}: could not read TOML ({exc})")
        return None
    return value


def validate_repository(root: Path, tag: str | None = None) -> list[str]:
    """Return all release-version mismatches; an empty list means the repo is consistent."""
    errors: list[str] = []
    version_path = root / "VERSION"
    try:
        version = version_path.read_text(encoding="utf-8").strip()
        python_version = python_distribution_version(version)
    except (OSError, ValueError) as exc:
        return [f"{version_path}: {exc}"]

    if tag is not None and tag != f"v{version}":
        errors.append(f"Git tag {tag!r} does not match VERSION; expected 'v{version}'")

    project_files = (
        ("mccarthy-ai", root / "pyproject.toml"),
        ("mccarthy-backend", root / "backend" / "pyproject.toml"),
        ("mccarthy-ml", root / "ml_engine" / "pyproject.toml"),
    )
    for project_name, path in project_files:
        data = _read_toml(path, errors)
        if data is None:
            continue
        project = data.get("project")
        actual = project.get("version") if isinstance(project, dict) else None
        if actual != python_version:
            errors.append(
                f"{path}: {project_name} version is {actual!r}; expected PEP 440 {python_version!r}"
            )

    package = _read_json(root / "frontend" / "package.json", errors)
    if package is not None and package.get("version") != version:
        errors.append(
            f"frontend/package.json: version is {package.get('version')!r}; expected {version!r}"
        )

    package_lock = _read_json(root / "frontend" / "package-lock.json", errors)
    if package_lock is not None:
        if package_lock.get("version") != version:
            errors.append(
                "frontend/package-lock.json: top-level version is "
                f"{package_lock.get('version')!r}; expected {version!r}"
            )
        packages = package_lock.get("packages")
        root_package = packages.get("") if isinstance(packages, dict) else None
        lock_version = root_package.get("version") if isinstance(root_package, dict) else None
        if lock_version != version:
            errors.append(
                "frontend/package-lock.json: packages[''] version is "
                f"{lock_version!r}; expected {version!r}"
            )

    version_module = root / "backend" / "mccarthy_api" / "_version.py"
    try:
        module = ast.parse(version_module.read_text(encoding="utf-8"), filename=str(version_module))
    except (OSError, SyntaxError) as exc:
        errors.append(f"{version_module}: could not read version constant ({exc})")
    else:
        app_version: str | None = None
        for statement in module.body:
            if (
                isinstance(statement, ast.Assign)
                and any(
                    isinstance(target, ast.Name) and target.id == "__version__"
                    for target in statement.targets
                )
                and isinstance(statement.value, ast.Constant)
                and isinstance(statement.value.value, str)
            ):
                app_version = statement.value.value
        if app_version != version:
            errors.append(f"{version_module}: __version__ is {app_version!r}; expected {version!r}")

    lock = _read_toml(root / "uv.lock", errors)
    if lock is not None:
        packages = lock.get("package")
        by_name = (
            {
                item.get("name"): item
                for item in packages
                if isinstance(item, dict) and isinstance(item.get("name"), str)
            }
            if isinstance(packages, list)
            else {}
        )
        for project_name in ("mccarthy-ai", "mccarthy-backend", "mccarthy-ml"):
            item = by_name.get(project_name)
            actual = item.get("version") if isinstance(item, dict) else None
            if actual != python_version:
                errors.append(
                    f"uv.lock: {project_name} version is {actual!r}; "
                    f"expected PEP 440 {python_version!r}"
                )

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tag",
        help="Optional Git tag to validate against VERSION (for example v0.9.0-beta).",
    )
    args = parser.parse_args()
    repository_root = Path(__file__).resolve().parents[1]
    errors = validate_repository(repository_root, args.tag)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    version = (repository_root / "VERSION").read_text(encoding="utf-8").strip()
    if args.tag:
        print(f"Release tag {args.tag} matches all project version metadata.")
    else:
        print(f"All project version metadata is synchronized at {version}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
