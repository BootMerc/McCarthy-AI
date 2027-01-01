"""Tests for the self-hosted storage archive and restore contract."""

from __future__ import annotations

import io
import tarfile
from pathlib import Path

import pytest

from mccarthy_api.operations import storage_archive
from mccarthy_api.operations.storage_archive import (
    StorageArchiveError,
    create_archive,
    main,
    restore_archive,
    verify_archive,
)


def _write_file(root: Path, relative: str, content: bytes) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def test_create_verify_and_restore_round_trip(tmp_path: Path) -> None:
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    source.mkdir()
    destination.mkdir()
    _write_file(source, "raw/dataset.csv", b"id,value\n001,42\n")
    _write_file(source, "artifacts/model.bin", b"\x00\x01\xfe")
    _write_file(destination, "old/obsolete.txt", b"remove this")
    archive_path = tmp_path / "backup" / "storage.tar.gz"

    created = create_archive(source, archive_path)
    verified = verify_archive(archive_path, destination)
    restored = restore_archive(archive_path, destination)

    assert created == verified == restored
    assert (destination / "raw/dataset.csv").read_bytes() == b"id,value\n001,42\n"
    assert (destination / "artifacts/model.bin").read_bytes() == b"\x00\x01\xfe"
    assert not (destination / "old").exists()
    assert not list(destination.glob(".restore-*"))


def test_create_archive_rejects_target_inside_storage(tmp_path: Path) -> None:
    storage = tmp_path / "storage"
    storage.mkdir()

    with pytest.raises(StorageArchiveError, match="outside the storage volume"):
        create_archive(storage, storage / "backup.tar.gz")


def test_create_archive_does_not_overwrite_existing_file(tmp_path: Path) -> None:
    storage = tmp_path / "storage"
    storage.mkdir()
    archive_path = tmp_path / "storage.tar.gz"
    archive_path.write_bytes(b"keep")

    with pytest.raises(FileExistsError):
        create_archive(storage, archive_path)

    assert archive_path.read_bytes() == b"keep"


def test_cli_create_verify_and_restore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    storage = tmp_path / "storage"
    storage.mkdir()
    _write_file(storage, "probe.txt", b"before")
    archive_path = tmp_path / "storage.tar.gz"
    monkeypatch.setattr(storage_archive, "STORAGE_ROOT", storage)

    assert main(["create", str(archive_path)]) == 0
    (storage / "probe.txt").write_bytes(b"after")
    assert main(["verify", str(archive_path)]) == 0
    assert main(["restore", str(archive_path)]) == 0
    assert (storage / "probe.txt").read_bytes() == b"before"


def test_restore_rejects_path_traversal_without_changing_storage(tmp_path: Path) -> None:
    storage = tmp_path / "storage"
    storage.mkdir()
    _write_file(storage, "keep.txt", b"original")
    archive_path = tmp_path / "malicious.tar.gz"
    with tarfile.open(archive_path, mode="w:gz") as archive:
        payload = b"outside"
        member = tarfile.TarInfo("../escape.txt")
        member.size = len(payload)
        archive.addfile(member, io.BytesIO(payload))

    with pytest.raises(StorageArchiveError, match="Unsafe archive path"):
        restore_archive(archive_path, storage)

    assert (storage / "keep.txt").read_bytes() == b"original"
    assert not (tmp_path / "escape.txt").exists()


def test_restore_rejects_external_symlink_target(tmp_path: Path) -> None:
    storage = tmp_path / "storage"
    storage.mkdir()
    archive_path = tmp_path / "malicious-link.tar.gz"
    with tarfile.open(archive_path, mode="w:gz") as archive:
        member = tarfile.TarInfo("external-link")
        member.type = tarfile.SYMTYPE
        member.linkname = "../../outside"
        archive.addfile(member)

    with pytest.raises(StorageArchiveError, match="Unsafe archive member"):
        verify_archive(archive_path, storage)


def test_restore_rolls_back_existing_files_if_installation_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    source.mkdir()
    destination.mkdir()
    _write_file(source, "new.txt", b"new data")
    _write_file(destination, "old.txt", b"original data")
    archive_path = tmp_path / "storage.tar.gz"
    create_archive(source, archive_path)

    original_replace = Path.replace

    def fail_staged_install(path: Path, target: Path) -> Path:
        if path.parent.name.startswith(".restore-staging-"):
            raise OSError("simulated storage installation failure")
        return original_replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_staged_install)

    with pytest.raises(OSError, match="simulated storage installation failure"):
        restore_archive(archive_path, destination)

    assert (destination / "old.txt").read_bytes() == b"original data"
    assert not (destination / "new.txt").exists()
    assert not list(destination.glob(".restore-*"))


def test_verify_rejects_duplicate_members(tmp_path: Path) -> None:
    storage = tmp_path / "storage"
    storage.mkdir()
    archive_path = tmp_path / "duplicate.tar.gz"
    with tarfile.open(archive_path, mode="w:gz") as archive:
        for content in (b"first", b"second"):
            member = tarfile.TarInfo("same.txt")
            member.size = len(content)
            archive.addfile(member, io.BytesIO(content))

    with pytest.raises(StorageArchiveError, match="Duplicate archive path"):
        verify_archive(archive_path, storage)
