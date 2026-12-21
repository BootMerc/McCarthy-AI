# Phase 3: Dataset ingestion and lifecycle

**Status:** P3-CP1 through P3-CP6 are owner-approved, committed and pushed. CP5's hosted CI setup
fix `feb6bdd` passed in run #16. CP6 is pushed as `ee4efe4`; its hosted Actions run #17 was queued
at the time of this update. All local unit, real-service integration and live Chromium checks passed,
and the isolated CP6 test resources were removed after exact-name owner confirmation.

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
  A dispatcher/reconciliation mechanism recovers queued jobs when Redis publication fails; do not
  make successful upload persistence depend on Redis being available for the database transaction.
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

**Status:** owner-approved, committed and pushed as `cd60bf4`.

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
  `HANDOFF.md` were not changed.

## P3-CP3: Ingestion engine and worker

**Status:** owner-approved on 2026-12-21, committed and pushed as `a6961f2`
(`feat(datasets): add ingestion worker and parquet snapshots`). Hosted CI run #13 passed all three
jobs on follow-up commit `1573568` after the workflow supplied `API_PROXY_TARGET` to the isolated
integration test.

**Implementation delivered (2026-12-20)**

- Added `python-calamine` and PyArrow as production backend dependencies, with `httpx` only in the
  development dependency group for the real-service integration test.
- CSV parsing uses strict streaming rows, UTF BOM/UTF-8 detection with Windows-1252 fallback and
  delimiter sniffing. XLS/XLSX parsing uses Calamine and selects the first worksheet. XLSX ZIP
  archives are checked for OOXML structure, macro payloads, encrypted members, entry count,
  compression ratio and total uncompressed size; XLS checks its OLE container signature.
- All columns are scanned as text before type inference and a second streaming pass writes batched,
  Zstandard-compressed Parquet. Leading-zero identifiers remain strings; integers outside int64
  remain strings rather than silently losing precision. Header normalization, malformed CSV,
  inconsistent row width, cell size and configured row/column limits are enforced.
- Profiles include column type, null count, bounded distinct-count metadata, representative
  examples, numeric/date ranges and bounded top values. A ready version stores the Parquet storage
  key and byte size, row/column counts, profile and completion timestamp.
- Raw file size and SHA-256 are checked before and after parsing. The Parquet artifact is written
  under a private staging path, checked against the free-space reserve, fsync'd and atomically
  published under a server-generated key. Failed or stale work removes its unreferenced snapshot.
- Added durable PostgreSQL dispatch scheduling, Celery Beat dispatch/reconciliation, atomic job
  claims, task-ID-bound heartbeat leases, duplicate-delivery protection, exponential retry timing,
  bounded attempts, stale-worker recovery and terminal safe error codes. PostgreSQL remains the
  lifecycle source of truth; Redis/Celery transports work.
- The per-user storage quota now counts both raw uploads and generated Parquet files. Worker
  completion locks the owner row and checks the combined quota before marking the version ready.
- Added migration `0004_ingestion_dispatch` for dispatch/retry timing and Parquet artifact size,
  updated settings and Compose's ingest worker to run Beat, and regenerated frontend OpenAPI types.

**Observed verification (2026-12-20)**

- `uv run ruff check .`, `uv run mypy`, `uv run pytest -q`, `uv lock --check` and `git diff --check`
  passed. The default Python suite reports 329 passed; real integration tests are deselected from
  the default local run and exercised in the isolated stack.
- Alembic head is `0004_ingestion_dispatch`; the isolated migration service completed successfully.
- `scripts/stack-smoke.ps1` passed all 18 PostgreSQL/Redis integration tests, including real API
  uploads, raw file access from the worker's shared volume, Parquet output and metadata, malformed
  CSV rejection, duplicate task delivery and stale worker recovery. The live Chromium authentication
  regression passed (1 test). API and both workers became healthy.
- The exact isolated Compose project was confirmed before cleanup. Its six containers, network,
  three temporary volumes and uniquely tagged backend image were removed. Normal development
  containers/volumes were not used or changed.
- Frontend `npm run api:types`, `api:types:check`, `typecheck`, `lint`, `test` (10 passed) and
  `build` passed. The generated API schema matches FastAPI OpenAPI.
- Owner approval was recorded on 2026-12-21. Implementation was committed and pushed as
  `a6961f2`. Hosted GitHub Actions run #12 initially exposed a missing `API_PROXY_TARGET` in the
  Compose integration step; workflow-only fix `1573568` supplied `http://127.0.0.1:8000`, and run
  #13 passed Backend quality, Frontend quality and Compose integration. The `.env`, normal
  development database/volumes and pre-existing untracked `HANDOFF.md` were not changed.

**Known CP3 boundaries**

- Excel currently reads the first worksheet only. An Excel numeric cell with a display-only custom
  format for leading zeroes may be read as a number by the engine; store identifiers as text in the
  workbook to preserve those zeroes. The XLSX fixture covers text identifier cells; a legacy binary
  `.xls` fixture is not yet part of the integration suite.
- Malware scanning, encryption-at-rest, production storage isolation, backup/restore, retention and
  operational monitoring remain production-readiness work. Dataset UI is complete in CP4; safe
  deletion/purge and storage reconciliation are implemented locally in CP5; full Phase 3 acceptance
  remains CP6.

## Remaining Phase 3 checkpoints

### P3-CP2: Secure upload and dataset API

Implemented, approved and pushed as `cd60bf4`. The frontend is complete in CP4; the remaining Phase
3 work after CP2 is CP5 safe deletion and CP6 full Phase 3 acceptance.

### P3-CP3: Ingestion engine and worker

Owner-approved and pushed as `a6961f2`. Hosted CI run #13 passed on follow-up commit `1573568`.
Remaining known boundaries are first-sheet-only Excel support, no binary `.xls` fixture yet, and
production storage controls.

### P3-CP4: Dataset frontend

**Status:** owner-approved, committed and pushed as `8d2a3cb`.

Delivered:

- Replaced the `/datasets` placeholder with a responsive dataset library, paginated owner dataset
  list, drag-and-drop/file-picker upload for CSV/XLSX/XLS, upload feedback and server-driven file,
  row, column, queue and storage-quota information.
- Added dataset details, rename, immutable version uploads, version history and queued/processing/
  ready/failed states. Detail pages refresh while ingestion remains queued or processing.
- Exposed the stored bounded ingestion profile from dataset-version detail responses.
- Added an authenticated, owner-scoped Parquet preview endpoint. It returns at most 50 rows and
  50 columns (the UI requests 20 rows), truncates text cells to 200 characters and sets
  `Cache-Control: no-store`. Non-ready versions return a stable conflict; foreign dataset/version
  IDs return 404.
- Added frontend tests for list/quota, CSRF-protected upload and navigation, size-limit feedback,
  queued state, profile and preview rendering. Added integration assertions for profile/preview
  content and cross-owner preview rejection.
- Updated the workspace browser smoke test to exercise a dataset upload through the real UI with a
  mocked API, including the CSRF header and queued processing state.

**Observed verification at approval (2026-12-21)**

- Backend: Ruff format/check, mypy, default pytest (`329 passed, 18 deselected`), `uv lock --check`,
  Compose config and `git diff --check` passed.
- Frontend: Prettier, OpenAPI type drift, TypeScript, ESLint, Vitest (`15 passed`), production build
  and Playwright (`9 passed, 1 skipped` with one worker) passed.
- The isolated `scripts/stack-smoke.ps1` run applied migration 0004 and passed all 18 real
  PostgreSQL/Redis integration tests, including dataset profile, Parquet preview and cross-owner
  preview assertions. The live Chromium authentication test also passed (1 test). The API and both
  workers became healthy. After explicit approval, all six temporary containers, the isolated network, three disposable volumes and the uniquely tagged image were removed. The normal development stack and volumes were not used or changed.

### P3-CP5: Safe deletion and storage reconciliation

**Status:** owner-approved, implemented, committed and pushed. Local unit, frontend, browser-mock,
typing, formatting and build checks pass. All 21 real PostgreSQL/Redis integration tests and the live
Chromium test also pass. Hosted CI for the CP5 commit is pending.

Delivered:

- Added `GET /datasets/{dataset_id}/deletion-impact`, scoped to the authenticated owner and marked
  `Cache-Control: no-store`. The response enumerates every version, processing-job counts, raw and
  Parquet file counts/bytes, total bytes and blockers for queued/running ingestion.
- The server signs the canonical impact fingerprint with HMAC-SHA-256 using a protocol-specific
  subkey derived from `SECRET_KEY`, bound to the owner and dataset, and expires the token after five
  minutes. The DELETE route locks the owner and dataset, then jobs before versions to match the
  ingestion worker's lock order. It recomputes the impact before accepting the token.
- Expired/stale confirmation and active-job blockers return `409` with a fresh impact and do not
  delete rows or files. A successful confirmed cascade writes every raw-upload and Parquet key to
  `storage_deletions` in the same database transaction that deletes the dataset and cascaded rows.
- Added a bounded ingest-queue purge task. It uses `FOR UPDATE SKIP LOCKED`, idempotent file removal,
  retryable journal states and capped exponential retry delays. Beat runs purge every 30 seconds.
- Added reconciliation before the ingest worker starts and a daily Beat task. It scans `.staging`,
  `raw` and `parquet`, ignores symlinks, preserves database-referenced keys, applies a 24-hour grace
  period and deletes at most 500 orphan files in a pass. Fresh staging files are preserved while
  stale `.part` files left by interrupted processes are removed.
- Replaced the dataset details placeholder with a complete deletion-impact dialog. The dialog shows
  versions, filenames, ingestion status, rows/columns, per-file-kind counts and bytes, job counts,
  blockers and expiry. Explicit acknowledgement is required; a stale response refreshes the impact
  and clears the acknowledgement.
- Added unit coverage for token binding/expiry/tampering, journal retries, reconciliation limits,
  worker startup order and Beat registration. Added real-service integration coverage for owner
  isolation, stale token rejection, successful deletion and purge, running-job blockers and orphan
  reconciliation.

**Observed local verification (2026-12-21)**

- Backend: 336 passed, 21 real-service integration tests deselected; Ruff, mypy, lockfile,
  `docker compose config --quiet` and `git diff --check` passed.
- Frontend: OpenAPI type drift, Prettier, TypeScript, ESLint, Vitest (`18 passed`), production build
  and Playwright (`9 passed, 1 skipped`) passed.
- The owner stopped the normal development Compose stack before isolated testing. The isolated
  project started successfully; the final rerun passed all 21 PostgreSQL/Redis integration tests in
  23.27 seconds, and the live Chromium test passed in 6.4 seconds. After the owner confirmed the
  exact project name, all six disposable containers, three volumes, network, tagged image and
  temporary override were removed and absence was verified. The normal stack was not changed.
- The owner approved CP5 and instructed the assistant to remove the isolated stack and push the
  checkpoint. The commit is pushed. Hosted CI run #15 exposed the test-environment setup gap; the
  workflow-only follow-up `feb6bdd` fixed it and run #16 passed all three jobs.

### P3-CP6: Integration and Phase 3 exit

Exercise registration/login through upload, processing, list, detail/preview and deletion against
real PostgreSQL, Redis, workers and Chromium. Include invalid/oversized files, quota, ownership,
worker retries, stale deletion confirmation and storage cleanup. Update architecture/security/progress
records and obtain owner approval before Phase 4 begins.

**CP6 implementation and observed results:**

- The existing real-service suite covers file/request limits, quota, owner isolation, malformed CSV,
  worker retry/recovery, stale deletion tokens, active-job blockers and old-orphan reconciliation.
- `backend/tests/integration/test_dataset_ingestion_worker.py` now completes the real lifecycle by
  deleting the processed datasets through the API and waiting for the deployed ingest worker to
  mark all five expected raw/Parquet deletion-journal rows done. It also verifies the deleted
  datasets return `404`.
- `frontend/e2e/auth-live.spec.ts` now exercises registration/login, browser CSV upload, worker
  processing, ready state, preview with leading-zero identifiers, column profile, library/detail
  navigation and explicitly confirmed deletion against the real stack.
- Observed checks: 336 Python unit tests passed; all 21 PostgreSQL/Redis/worker integration tests
  passed in 25.65s; the live Chromium lifecycle passed in 14.7s; the regular Playwright suite passed
  9 tests with the live test skipped by design. Ruff, mypy, Prettier, ESLint, TypeScript, OpenAPI
  drift, 18 Vitest tests, production build, Compose validation and `git diff --check` passed.
- Isolated project `mccarthy-stack-smoke-20261221-030706-ee79694b` remains active pending exact-name
  owner confirmation for removal. The normal development project and `.env` were not changed.

CP6 code and documentation were owner-approved, committed as `ee4efe4` and pushed to `origin/main`.
The exact-name isolated cleanup completed and was verified. Phase 3 is complete; Phase 4 may now be
planned as the next phase under its own checkpoint approval.

## Verification policy

Follow [ADR-0011](adr/0011-development-and-verification-protocol.md): work one checkpoint at a time,
record only observed command results as verified, preserve the existing `.env` and data volumes,
and stop for owner review at each checkpoint. The roadmap remains the phase-level overview; this
document records the Phase 3 implementation contract and checkpoint gates.
