"""Private, bounded storage for immutable dataset source uploads."""

from __future__ import annotations

import hashlib
import os
import shutil
import unicodedata
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO
from uuid import UUID, uuid4

from starlette.datastructures import UploadFile

from mccarthy_api.core.settings import Settings

MEBIBYTE = 1024 * 1024
UPLOAD_CHUNK_BYTES = MEBIBYTE
SUPPORTED_EXTENSIONS = frozenset({".csv", ".xlsx", ".xls"})


class UnsupportedFileType(ValueError):
    """The source filename does not have a supported dataset extension."""


class EmptyUpload(ValueError):
    """The submitted file contained no bytes."""


class UploadTooLarge(ValueError):
    """The upload exceeded the configured per-file byte limit."""


class StorageQuotaExceeded(ValueError):
    """The upload would exceed the owner's configured storage quota."""


class StorageSpaceLow(RuntimeError):
    """The storage volume cannot retain the configured free-space reserve."""


class StorageUnavailable(RuntimeError):
    """The configured storage directory could not be accessed safely."""


@dataclass(frozen=True, slots=True)
class StoredUpload:
    """Metadata for one source file atomically moved into private storage."""

    storage_key: str
    original_filename: str
    source_format: str
    size_bytes: int
    sha256: str
    declared_content_type: str | None


def normalize_upload_filename(value: str | None) -> tuple[str, str]:
    """Return a bounded display filename and its supported lower-case format."""
    if not value:
        raise UnsupportedFileType("A filename is required.")

    # Browsers normally send a basename, but strip both POSIX and Windows paths anyway.
    filename = unicodedata.normalize("NFC", value.replace("\\", "/").rsplit("/", 1)[-1])
    filename = "".join(
        character for character in filename if not unicodedata.category(character).startswith("C")
    )
    filename = filename.strip().strip(".")
    if not filename:
        raise UnsupportedFileType("A valid filename is required.")

    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFileType("Only CSV, XLSX and XLS files are supported.")

    # Retain the extension even when a browser supplies an unusually long filename.
    if len(filename) > 255:
        filename = filename[: 255 - len(suffix)] + suffix
    return filename, suffix[1:]


def storage_root(settings: Settings) -> Path:
    """Resolve and create the configured private storage root."""
    try:
        root = settings.storage_root.expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(root, 0o700)
        if not root.is_dir():
            raise OSError("storage root is not a directory")
        return root
    except OSError as exc:
        raise StorageUnavailable("The storage volume is unavailable.") from exc


def resolve_storage_path(settings: Settings, storage_key: str) -> Path:
    """Resolve a relative storage key and reject absolute paths or traversal."""
    key = PurePosixPath(storage_key)
    if key.is_absolute() or not key.parts or any(part in {"", ".", ".."} for part in key.parts):
        raise StorageUnavailable("The storage key is invalid.")

    root = storage_root(settings)
    try:
        result = root.joinpath(*key.parts).resolve()
        result.relative_to(root)
    except (OSError, ValueError) as exc:
        raise StorageUnavailable("The storage key is invalid.") from exc
    return result


def _check_free_space(settings: Settings, root: Path, next_chunk_bytes: int) -> None:
    try:
        free_bytes = shutil.disk_usage(root).free
    except OSError as exc:
        raise StorageUnavailable("The storage volume is unavailable.") from exc

    reserve_bytes = settings.storage_min_free_mb * MEBIBYTE
    if free_bytes - next_chunk_bytes < reserve_bytes:
        raise StorageSpaceLow("The storage volume is low on free space.")


def ensure_storage_reserve(settings: Settings, estimated_next_bytes: int = 0) -> None:
    """Keep the configured free-space reserve while creating derived artifacts."""
    _check_free_space(settings, storage_root(settings), estimated_next_bytes)


def _copy_bounded(
    source: BinaryIO,
    destination: BinaryIO,
    *,
    settings: Settings,
    root: Path,
    quota_remaining_bytes: int,
) -> tuple[int, str]:
    """Copy in bounded chunks while hashing and enforcing every storage limit."""
    maximum_upload_bytes = settings.max_upload_mb * MEBIBYTE
    digest = hashlib.sha256()
    size_bytes = 0
    while chunk := source.read(UPLOAD_CHUNK_BYTES):
        next_size = size_bytes + len(chunk)
        if next_size > maximum_upload_bytes:
            raise UploadTooLarge
        if next_size > quota_remaining_bytes:
            raise StorageQuotaExceeded
        _check_free_space(settings, root, len(chunk))
        destination.write(chunk)
        digest.update(chunk)
        size_bytes = next_size

    if size_bytes == 0:
        raise EmptyUpload
    destination.flush()
    os.fsync(destination.fileno())
    return size_bytes, digest.hexdigest()


def store_upload(
    upload: UploadFile,
    settings: Settings,
    *,
    owner_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    quota_remaining_bytes: int,
) -> StoredUpload:
    """Stream one file into a random staging file, then atomically publish its storage key."""
    filename, source_format = normalize_upload_filename(upload.filename)
    # Starlette records the exact number of bytes parsed for an UploadFile. Reject an
    # over-limit body before applying the remaining account quota, so the primary
    # per-file limit is reported consistently when both limits would be exceeded.
    declared_size = upload.size
    if declared_size is not None and declared_size > settings.max_upload_mb * MEBIBYTE:
        raise UploadTooLarge
    if quota_remaining_bytes <= 0:
        raise StorageQuotaExceeded

    root = storage_root(settings)
    _check_free_space(settings, root, 0)

    storage_key = f"raw/{owner_id}/{dataset_id}/{version_id}.{source_format}"
    final_path = resolve_storage_path(settings, storage_key)
    staging_directory = root / ".staging"
    try:
        staging_directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        staging_path = staging_directory / f"{uuid4().hex}.part"
    except OSError as exc:
        raise StorageUnavailable("The storage volume is unavailable.") from exc

    size_bytes = 0
    sha256 = ""
    try:
        upload.file.seek(0)
        with staging_path.open("xb") as destination:
            with suppress(OSError):
                os.chmod(staging_path, 0o600)
            size_bytes, sha256 = _copy_bounded(
                upload.file,
                destination,
                settings=settings,
                root=root,
                quota_remaining_bytes=quota_remaining_bytes,
            )

        final_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if final_path.exists():
            raise StorageUnavailable("A generated storage key already exists.")
        os.replace(staging_path, final_path)
    except (EmptyUpload, UploadTooLarge, StorageQuotaExceeded, StorageSpaceLow, StorageUnavailable):
        staging_path.unlink(missing_ok=True)
        raise
    except OSError as exc:
        staging_path.unlink(missing_ok=True)
        raise StorageUnavailable("The upload could not be stored.") from exc

    declared_content_type = upload.content_type.strip()[:255] if upload.content_type else None
    return StoredUpload(
        storage_key=storage_key,
        original_filename=filename,
        source_format=source_format,
        size_bytes=size_bytes,
        sha256=sha256,
        declared_content_type=declared_content_type,
    )


def remove_storage_key(settings: Settings, storage_key: str) -> None:
    """Remove one internally recorded storage key without allowing path traversal."""
    path = resolve_storage_path(settings, storage_key)
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        raise StorageUnavailable(
            "The uploaded file could not be removed after a failed transaction."
        ) from exc
