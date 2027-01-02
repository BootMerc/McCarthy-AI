"""Create, validate and safely restore the application's persistent file volume."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tarfile
import uuid
from pathlib import Path, PurePosixPath

STORAGE_ROOT = Path(os.environ.get("MCCARTHY_STORAGE_ROOT", "/app/storage"))
_RESERVED_PREFIXES = (".restore-staging-", ".restore-previous-")


class StorageArchiveError(RuntimeError):
    """Raised when a storage archive is invalid or cannot be restored safely."""


def _remove_path(path: Path) -> None:
    """Remove one filesystem entry without following a symlink."""
    if path.is_symlink() or not path.is_dir():
        path.unlink(missing_ok=True)
    else:
        shutil.rmtree(path)


def _validate_members(archive: tarfile.TarFile, destination: Path) -> list[tarfile.TarInfo]:
    """Reject unsafe, duplicate or operator-reserved archive paths before extraction."""
    members = archive.getmembers()
    seen: set[str] = set()
    for member in members:
        path = PurePosixPath(member.name)
        if (
            path.is_absolute()
            or not path.parts
            or any(part in {"", ".", ".."} for part in path.parts)
        ):
            raise StorageArchiveError(f"Unsafe archive path: {member.name!r}")
        if path.parts[0].startswith(_RESERVED_PREFIXES):
            raise StorageArchiveError(f"Archive uses a reserved restore path: {member.name!r}")
        normalized = path.as_posix()
        if normalized in seen:
            raise StorageArchiveError(f"Duplicate archive path: {member.name!r}")
        seen.add(normalized)
        try:
            tarfile.data_filter(member, str(destination))
        except (tarfile.FilterError, OSError, ValueError) as exc:
            raise StorageArchiveError(f"Unsafe archive member {member.name!r}: {exc}") from exc
    return members


def create_archive(storage_root: Path, archive_path: Path) -> dict[str, int]:
    """Write a gzip-compressed archive of storage contents without overwriting a file."""
    root = storage_root.resolve(strict=True)
    if not root.is_dir():
        raise StorageArchiveError(f"Storage root is not a directory: {root}")
    target = archive_path.resolve()
    if target.is_relative_to(root):
        raise StorageArchiveError("The archive must be written outside the storage volume")
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)

    try:
        with tarfile.open(target, mode="x:gz", compresslevel=6) as archive:
            for child in sorted(root.iterdir(), key=lambda item: item.name):
                if child.name.startswith(_RESERVED_PREFIXES):
                    continue
                archive.add(child, arcname=child.name, recursive=True)
        result = verify_archive(target, root)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return result


def verify_archive(archive_path: Path, destination: Path) -> dict[str, int]:
    """Check archive readability, member paths and the total uncompressed byte count."""
    root = destination.resolve(strict=True)
    if not root.is_dir():
        raise StorageArchiveError(f"Restore destination is not a directory: {root}")
    try:
        with tarfile.open(archive_path, mode="r:gz") as archive:
            members = _validate_members(archive, root)
    except (tarfile.TarError, OSError) as exc:
        raise StorageArchiveError(f"Cannot read storage archive {archive_path}: {exc}") from exc
    return {
        "member_count": len(members),
        "uncompressed_bytes": sum(member.size for member in members if member.isfile()),
    }


def restore_archive(archive_path: Path, storage_root: Path) -> dict[str, int]:
    """Restore an archive using staging and rollback if installation fails."""
    root = storage_root.resolve(strict=True)
    if not root.is_dir():
        raise StorageArchiveError(f"Storage root is not a directory: {root}")
    summary = verify_archive(archive_path, root)
    token = uuid.uuid4().hex
    staging = root / f".restore-staging-{token}"
    previous = root / f".restore-previous-{token}"
    staging.mkdir(mode=0o700)
    previous.mkdir(mode=0o700)

    try:
        with tarfile.open(archive_path, mode="r:gz") as archive:
            archive.extractall(path=staging, filter="data")

        moved_previous: list[str] = []
        installed: list[str] = []
        try:
            for child in list(root.iterdir()):
                if child in {staging, previous}:
                    continue
                child_name = child.name
                (root / child_name).replace(previous / child_name)
                moved_previous.append(child_name)

            for child in sorted(staging.iterdir(), key=lambda item: item.name):
                child_name = child.name
                (staging / child_name).replace(root / child_name)
                installed.append(child_name)
        except Exception:
            for child_name in reversed(installed):
                _remove_path(root / child_name)
            for child_name in moved_previous:
                (previous / child_name).replace(root / child_name)
            raise

        shutil.rmtree(previous)
        shutil.rmtree(staging)
    except Exception:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        if previous.exists():
            for child in list(previous.iterdir()):
                target = root / child.name
                if not target.exists() and not target.is_symlink():
                    child.replace(target)
            shutil.rmtree(previous, ignore_errors=True)
        raise
    return summary


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="operation", required=True)
    for operation in ("create", "verify", "restore"):
        command = subparsers.add_parser(operation)
        command.add_argument("archive", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the storage archive operation inside the backend runtime container."""
    arguments = _build_parser().parse_args(argv)
    try:
        if arguments.operation == "create":
            summary = create_archive(STORAGE_ROOT, arguments.archive)
        elif arguments.operation == "verify":
            summary = verify_archive(arguments.archive, STORAGE_ROOT)
        else:
            summary = restore_archive(arguments.archive, STORAGE_ROOT)
    except (OSError, StorageArchiveError, tarfile.TarError) as exc:
        print(f"Storage archive {arguments.operation} failed: {exc}", file=sys.stderr)
        return 2
    print(
        f"Storage archive {arguments.operation} completed: "
        f"{summary['member_count']} entries, {summary['uncompressed_bytes']} bytes"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
