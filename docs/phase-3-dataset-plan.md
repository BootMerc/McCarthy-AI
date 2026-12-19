# Phase 3: Dataset ingestion and lifecycle

**Status:** P3-CP1 is owner-approved, committed and pushed. P3-CP2 (secure upload and dataset API)
is implemented and technically verified; awaiting owner review/approval. File parsing and worker
processing are not implemented yet.

## Goal

Make datasets a first-class, user-owned resource. A user can upload a CSV, XLSX or XLS file,
have it validated and processed by the dedicated ingestion worker, inspect its metadata and
preview, create new versions without overwriting prior uploads, and safely delete the dataset and
its stored files.

The original upload is immutable. Processing creates a Parquet snapshot and a profile that later
phases can use for exploration, preprocessing and training. The database is the source of truth
for dataset and job state; Redis/Celery transports work but does not own its lifecycle.

## Accepted design constraints

- One `Dataset` is a logical resource owned by one account. A dataset name is a display label;
  the original filename belongs to a version.
- Uploading a replacement to an existing dataset creates the next numbered `DatasetVersion`.
  It never overwrites a prior raw upload or snapshot. A new, unrelated upload creates a new
  `Dataset`.
- Supported source formats are CSV, XLSX and legacy XLS. Every source column is initially read
  as text; explicit type inference follows so identifier values such as `001234` retain their
  leading zeros.
- The raw file is stored under a server-generated opaque storage key. The browser filename and
  declared content type are untrusted metadata, not filesystem paths or proof of file type.
- Uploads are streamed and the configured byte limit is enforced during the stream. Parsing is
  isolated in `worker-ingest`, never performed inside the HTTP request.
- The processed representation is Parquet. A successful version must have a snapshot key,
  row/column counts and a completion timestamp. A failed version keeps a safe error code, not
  exception text or uploaded content.
- `IngestionJob` is durable PostgreSQL state. A worker must claim a queued job atomically and
  heartbeat while running. Duplicate Celery messages must not process one version concurrently.
  A later CP3 dispatch/reconciliation mechanism must recover queued jobs when Redis publication
  fails; do not make successful upload persistence depend on Redis being available for the
  database transaction.
- A `StorageDeletion` journal entry has no foreign key to the resource being deleted. It must
  survive the dataset/version cascade so a worker can retry file deletion after the rows are gone.
- Per-user ownership is enforced in database relationships and every API query; opaque UUIDs do
  not replace authorization.
- Existing settings remain the source of limits: 50 MiB uploads, 1,000,000 rows, 1,000 columns,
  2 GiB per-user storage quota, 1 GiB minimum free disk space and 20 queued ingestion jobs
  globally. Do not hardcode separate limits in the frontend.

## P3-CP1: Dataset domain and persistence

**Scope**

- Add SQLAlchemy records for `Dataset`, `DatasetVersion`, `IngestionJob` and `StorageDeletion`.
- Add the Alembic migration after `0002_accounts_sessions`.
- Enforce database invariants: owner and dataset foreign keys, cascading resource relationships,
  unique version numbers per dataset, unique storage keys, valid source formats and lifecycle
  states, non-negative counts/attempts, and required completion metadata for terminal states.
- Index owner listing, dataset version history, queued jobs, running-job heartbeats and due
  deletion work.
- Register all new models with Alembic metadata and test both migration lifecycle and real
  PostgreSQL constraints in a temporary schema.

**Out of scope**

- Upload endpoints, storage I/O and frontend upload screens (P3-CP2 / P3-CP4).
- CSV/Excel parsing, type inference, Parquet writing, profiling and real worker tasks (P3-CP3).
- Dataset listing/details API (P3-CP2) and visual exploration (Phase 4).
- Deletion-impact endpoints, purge worker and reconciliation command (P3-CP5).

**Implementation delivered (2026-12-19)**

- Authenticated `GET /datasets` with owner-scoped pagination and version-count summaries.
- Authenticated `GET /datasets/{id}` with version history and `PATCH /datasets/{id}` for renaming.
- `POST /datasets` creates a dataset and first version; `POST /datasets/{id}/versions` adds the
  next immutable version. Both accept exactly one multipart file; creation additionally accepts
  the dataset display name.
- `GET /system/limits` returns the active upload, row, column, queue and per-user storage limits,
  plus the authenticated user's used and remaining raw-upload quota.
- Files are copied in bounded chunks to a private staging file, SHA-256 hashed, `fsync`'d and
  atomically moved to a server-generated storage key. The API does not disclose storage keys or
  filesystem paths. Filename path components are stripped and the supported extensions are CSV,
  XLSX and XLS; the client MIME type is treated as untrusted metadata.
- Upload request-body size is bounded before Starlette spools multipart content. The per-file
  byte limit, per-user quota and minimum free-space reserve are enforced while copying. Per-owner
  row locking serializes quota checks; a PostgreSQL transaction-scoped advisory lock serializes
  the global queued-job cap.
- Dataset/version/job records are committed together. A database failure rolls back and removes
  the staged/published file. The job is persisted as `queued`; CP2 does not publish a Celery task.
- All reads and writes are scoped to the authenticated owner. Responses use `Cache-Control:
no-store`, stable error codes and no storage-path fields.

**Known CP2 boundaries**

- The extension is checked at upload time, but the actual file signature/content validation and
  defensive parsing are deferred to the CP3 ingestion worker. The declared content type is not
  trusted.
- Uploading `.xls`/`.xlsx` at CP2 stores the original bytes; it does not prove that the workbook
  parses. Row/column limits, type inference, Parquet conversion and profiling are CP3.
- A queued `IngestionJob` is durable state only. Worker dispatch, atomic job claims, heartbeats,
  retries and recovery/reconciliation are CP3.
- Dataset deletion, impact previews and storage purge remain CP5. There is no dataset frontend yet.

**Exit gate**

- Migration upgrades from the Phase 2 schema, downgrade removes only Phase 3 tables, and a fresh
  upgrade restores them.
- `alembic check` finds no model/migration drift.
- Real PostgreSQL tests verify ownership cascades, version uniqueness, valid digest/format/state
  constraints, ready/running state requirements and journal survival after source deletion.
- Python formatting, lint, mypy and unit tests pass. No unrelated frontend or account behavior
  changes.

**Observed verification (2026-12-19)**

- `scripts/verify.ps1 -SkipE2E` passed: 295 Python unit tests, 10 frontend tests, lint, formatting,
  mypy, TypeScript, OpenAPI drift, production frontend build, documentation formatting and Compose
  configuration.
- `scripts/stack-smoke.ps1` applied the migration to its isolated PostgreSQL database, confirmed
  Alembic metadata had no drift, and passed all 13 real PostgreSQL/Redis integration tests in
  11.91 seconds. The tests include migration downgrade/upgrade in a temporary schema, version and
  lifecycle constraints, owner cascades and storage-journal survival.
- The same isolated smoke run passed one live Chromium authentication test against the API. The
  six containers, network, three disposable volumes and uniquely tagged image were removed after
  the exact generated Compose project name was confirmed.
- Hosted GitHub Actions results for commit `5276b9c` are not recorded in this checkpoint. The
  latest previously inspected hosted run was on the base `main` commit, not on the CP1 commit.

The normal development database and its named volumes were not used or changed. P3-CP1 was
owner-approved and pushed as `5276b9c` (`feat(datasets): add dataset lifecycle persistence`).

## P3-CP2: Secure upload and dataset API

**Status:** implemented and technically verified; awaiting owner review/approval. Not committed or
pushed. Hosted GitHub Actions has not run against this uncommitted CP2 candidate.

**Exit gate and observed evidence (2026-12-19)**

- `python-multipart` is an explicit backend dependency; `uv.lock` is updated and the locked
  workspace resolves 78 packages.
- Unit tests cover filename normalization, path traversal rejection, server-generated keys,
  SHA-256 accuracy, empty/oversized uploads, staging cleanup and per-user remaining-quota checks.
- Real PostgreSQL/Redis tests cover create/list/detail/rename, immutable version numbering,
  persisted queued job state, stored file bytes, non-disclosure of storage keys, owner isolation,
  per-user quota, per-file and total-request size limits, multipart field abuse and global queue
  saturation.
- `scripts/verify.ps1 -SkipE2E` passed after the final CP2 source change: 305 Python unit tests,
  10 frontend tests, Ruff formatting/lint, mypy (24 source files), Prettier, ESLint, TypeScript,
  generated OpenAPI type consistency, Vite production build and Compose config.
- `scripts/stack-smoke.ps1` applied the existing migration chain to a disposable PostgreSQL
  database and passed all 17 real PostgreSQL/Redis integration tests in 14.69 seconds. The live
  Chromium authentication regression also passed (1 test, 4.3 seconds). API and both worker health
  checks passed. The exact isolated project was confirmed before its containers, network, three
  disposable volumes and uniquely tagged image were removed.
- `git diff --check` passed. The normal development database/volumes, `.env`, README and pre-existing
  `HANDOFF.md` were not changed. CP2 has not been committed or pushed.

## Remaining Phase 3 checkpoints

### P3-CP2: Secure upload and dataset API

Implemented as described above. Remaining work in Phase 3 is the CP3 ingestion engine/worker,
CP4 frontend, CP5 safe deletion and CP6 full Phase 3 acceptance.

### P3-CP3: Ingestion engine and worker

Add the Excel reader and Parquet writer dependencies. Implement CSV/XLSX/XLS parsing, text-first
loading, explicit type inference, row/column validation, profile generation, Parquet snapshots,
atomic job claims, heartbeats, retry/failure handling and queued-job redispatch/reconciliation.
Test real sample files, malformed inputs, worker loss and duplicate delivery.

### P3-CP4: Dataset frontend

Replace the `/datasets` placeholder with a dataset library, upload/dropzone experience, progress and
failure states, dataset details, column metadata and a bounded data preview. Use real APIs and
server-driven limits; the frontend must not be treated as the security boundary.

### P3-CP5: Safe deletion and storage reconciliation

Implement deletion-impact calculation, blockers, expiring/stale-detecting impact tokens, a
confirmed cascade, durable storage journal processing with idempotent retries and a reconciliation
command for old unreferenced files. The frontend must show the exact impact before enabling
confirmation. A stale impact returns `409` and deletes nothing.

### P3-CP6: Integration and Phase 3 exit

Exercise registration/login through upload, processing, list, detail/preview and deletion against
real PostgreSQL, Redis, workers and Chromium. Include invalid/oversized files, quota, ownership,
worker retries, stale deletion confirmation and storage cleanup. Update architecture/security/progress
records and obtain owner approval before Phase 4 begins.

## Verification policy

Follow [ADR-0011](adr/0011-development-and-verification-protocol.md): work one checkpoint at a time,
record only observed command results as verified, preserve the existing `.env` and data volumes,
and stop for owner review at each checkpoint. The roadmap remains the phase-level overview; this
document records the Phase 3 implementation contract and checkpoint gates.
