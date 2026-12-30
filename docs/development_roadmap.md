# Development roadmap

This roadmap follows the accepted decisions in [docs/adr/](adr/README.md). A phase is complete
only when its implementation, acceptance checks and owner review are recorded in
[PROGRESS.md](../PROGRESS.md). A planned feature or an accepted ADR is not a completed feature.

## Phase 1 — Project foundation

**Goal:** establish the repository, backend and ML package boundaries, local service stack,
frontend shell, repeatable verification and project documentation before product workflows begin.

| Checkpoint | Scope                                                                                                               | Current state               |
| ---------- | ------------------------------------------------------------------------------------------------------------------- | --------------------------- |
| CP0        | Read-only environment and repository preflight                                                                      | Owner-reported and approved |
| CP1        | Python workspace, settings, resource validation, lint and package boundaries                                        | Complete                    |
| CP2        | FastAPI application, PostgreSQL, Redis, Alembic baseline and integration tests                                      | Complete                    |
| CP3        | Backend image, migration gate, separate Celery workers and queues                                                   | Complete                    |
| CP4        | React frontend shell, typed OpenAPI client, frontend test/build foundation                                          | Complete                    |
| CP5        | CI, local verification and isolated stack-smoke scripts, architecture/roadmap/security docs and Phase 1 exit checks | Complete                    |

**Phase 1 exit gate:** Python and frontend lockfiles resolve without mutation; Ruff, mypy, pytest,
frontend lint/type/unit/build/format checks and OpenAPI drift checks pass; the browser smoke test
passes; Compose configuration is valid; a disposable stack proves migrations, API readiness and
both worker queues; CI executes the same quality gates; the docs accurately separate implemented
behavior from planned behavior. The owner reviews the evidence before Phase 2 starts.

## Phase 2 — Accounts, sessions and core user settings

Implement user accounts and password handling, login/logout, server-side sessions, revocation,
session expiry, CSRF protection, login rate limits and the deliberately narrow account settings
surface. The browser uses an opaque HttpOnly session cookie; unsafe requests require a
session-bound CSRF token. Email verification and password reset remain outside the MVP.

| Checkpoint | Scope                                                               | Exit gate                                                                               |
| ---------- | ------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| P2-CP1     | User/session persistence, migrations and validated configuration    | Real PostgreSQL migration and settings tests pass                                       |
| P2-CP2     | Password, session, CSRF and Redis throttling services               | Unit and real-Redis tests prove security invariants                                     |
| P2-CP3     | Authentication API, default-deny authorization and account settings | Real-service API tests prove privacy, session and ownership behavior                    |
| P2-CP4     | Registration/login UX, protected routes and account settings UI     | Frontend tests and browser flows pass                                                   |
| P2-CP5     | Full security integration and Phase 2 exit gate                     | Complete; local verification, isolated stack smoke, hosted CI and owner approval passed |

The detailed owner-approved decisions, exact defaults and checkpoint acceptance criteria are in
the [Phase 2 authentication plan](phase-2-authentication-plan.md). Checkpoints are completed one
at a time under ADR-0011; planning approval does not authorize implementation.

**Acceptance:** tests cover registration/login, invalid credentials, logout, session expiry and
revocation, CSRF rejection and session binding, cross-user access, rate limiting, and the defined
settings actions. See [ADR-0001](adr/0001-browser-authentication-server-side-sessions.md) and
[ADR-0007](adr/0007-scope-readings.md).

## Phase 3 — Dataset ingestion and lifecycle

**Checkpoint status:** P3-CP1 through P3-CP6 are owner-approved, committed and pushed. The CI-only
follow-up `feb6bdd` fixed the missing backend test `.env` setup and run #16 passed all three jobs.
P3-CP6 is pushed as `ee4efe4`; hosted Actions run #17 was queued at the time of this update. Local
verification passed: 336 Python unit tests, all 21 isolated PostgreSQL/Redis/worker integration tests,
one live Chromium dataset-lifecycle test, frontend checks, type/lint/build/format checks. The CP6
isolated stack and all its resources were removed after exact-name owner confirmation; the normal
development project was untouched. Phase 3 is complete; Phase 4 is the next phase to plan.
See the [Phase 3 dataset plan](phase-3-dataset-plan.md) for details.

Add authenticated dataset upload and management, enforcing size and row/column limits while data
is streamed. Parse CSV, XLSX and XLS on the ingest worker, preserve identifier text, profile the
dataset, and write immutable raw uploads plus Parquet snapshots. Add the deletion-impact and
confirmed-cascade flow with a retryable storage-deletion journal and reconciliation. The detailed
design and checkpoint gates are in the [Phase 3 dataset plan](phase-3-dataset-plan.md).

**Acceptance:** unit and real-service tests cover accepted/rejected file types, limits, parsing,
type inference, storage quota, worker failure/retry, persisted dataset state, deletion impact,
stale confirmation and file cleanup. See [ADR-0003](adr/0003-ingest-and-training-workers.md) and
[ADR-0008](adr/0008-deletion-by-confirmed-cascade.md).

**P3-CP6 exit evidence:** the live Chromium flow covers registration/login through dataset upload,
worker processing, preview/profile, library/detail navigation and confirmed deletion. The real
worker integration test also proves that deletion journal rows created by the API are consumed and
all associated raw/Parquet files are removed. See the [Phase 3 dataset plan](phase-3-dataset-plan.md)
and [PROGRESS.md](../PROGRESS.md) for exact test results and completion evidence.

## Phase 4 — Exploration and experiment preparation

Build dataset exploration and profiling visualizations, the experiment wizard, column selection,
data cleaning, split configuration, algorithm-option compatibility metadata, leakage warnings,
preprocessing preview and memory estimation. Fit preprocessing only on training data and support
both dense and sparse matrices under the accepted compatibility policy.

**Acceptance:** tests cover leakage prevention, missing values, categorical cardinality, unseen
categories, stratification preconditions, the preprocessing contract, dense/sparse selection,
memory limits and clear rejection of incompatible algorithm options. See
[ADR-0005](adr/0005-preprocessing-contract-and-matrix-format.md) and
[ADR-0007](adr/0007-scope-readings.md).

The owner-approved checkpoint sequence and detailed data contract are recorded in the
[Phase 4 experiment plan](phase-4-experiment-plan.md). P4-CP1 through P4-CP6 are owner-approved,
committed and pushed. Phase 4 was closed on 2026-12-24 after review of the CP6 local verification
evidence. Hosted GitHub Actions were not run for CP6.

| Checkpoint | Scope                                            | Current state                                 |
| ---------- | ------------------------------------------------ | --------------------------------------------- |
| P4-CP1     | Dataset exploration and profiling visualizations | Committed and pushed (`8d18c5f`)              |
| P4-CP2     | Experiment wizard foundation                     | Committed and pushed (`acde7b2`)              |
| P4-CP3     | Column selection and data cleaning               | Committed and pushed (`89aba48`)              |
| P4-CP4     | Splits, compatibility, and leakage               | Committed and pushed (ends at `96079bb`)      |
| P4-CP5     | Preprocessing preview and memory estimation      | Committed and pushed (ends at `ef555a0`)      |
| P4-CP6     | Integration and Phase 4 exit                     | Owner-approved and pushed (ends at `c3a9c9e`) |

**Phase 4 exit:** accepted by the owner on 2026-12-24. The CP6 local verification evidence is
recorded in `PROGRESS.md` and the [Phase 4 experiment plan](phase-4-experiment-plan.md). Hosted
GitHub Actions were not run for CP6.

## Phase 5 — Training, monitoring and safe artifacts

Implement the scikit-learn algorithm catalog (with optional XGBoost), asynchronous training,
atomic job claims, stage/heartbeat updates, cancellation at defined boundaries, evaluation
metrics and curves, incremental logs, and frontend polling. Save the estimator and preprocessing
pipeline together with skops; verify the trust allowlist, manifest, library versions, hashes and
round-trip predictions. The compatibility gate covers all supported catalog options and the
preprocessing grid before a combination is offered.

**Acceptance:** every catalog algorithm has a smoke test; workers route and execute jobs; worker
loss and retries are tested; evaluation and log cursors are correct; the artifact compatibility
gate passes positive and negative cases. See
[ADR-0003](adr/0003-ingest-and-training-workers.md),
[ADR-0004](adr/0004-artifact-format-skops.md),
[ADR-0005](adr/0005-preprocessing-contract-and-matrix-format.md) and
[ADR-0006](adr/0006-live-updates-by-polling.md).

The checkpoint sequence and acceptance gates are defined in the
[Phase 5 training plan](phase-5-training-plan.md). P5-CP1 through P5-CP6 are owner-approved,
committed and pushed. Phase 5 was formally closed on 2026-12-27 after review of the complete
implementation and verification evidence. The machine-learning package provides the
framework-independent 14-estimator catalog, a train/evaluate pipeline that reuses Phase 4 preparation
and fits only on training rows, and a version-pinned artifact save/load boundary. P5-CP4 added the
owner-scoped training-job migration and submission/admission API. P5-CP5 added the durable Celery
dispatcher, isolated worker execution, heartbeat/retry/recovery lifecycle, skops artifact publication,
and owner-scoped monitoring and cancellation API. P5-CP6 connected the authenticated browser flow to
the backend estimator catalog and submission API, with live run monitoring, evaluation results and
the complete real-service integration gate. GitHub Actions push run #68 passed Backend quality,
Frontend quality and Compose integration. Phase 6 — experiments, model registry and deletion — is next;
its detailed checkpoint plan was approved on 2026-12-28. P6-CP1 through P6-CP3 are owner-approved,
committed and pushed. The final CP3 follow-up passed hosted GitHub Actions run #111 across Backend
quality, Frontend quality and Compose integration. P6-CP4 is owner-approved, committed and pushed;
its final follow-up passed hosted CI run #114. P6-CP5 (confirmed deletion) is owner-approved and
pushed as `2b0dcaae80c92753bc5c3c0783193e321aabf8e2`; hosted GitHub Actions run #115 passed all
three required jobs. P6-CP6 is in local implementation and remains uncommitted. Its repository gate
passed (`550` Python tests, `64` frontend tests, Ruff, mypy, TypeScript, ESLint, Prettier, OpenAPI
consistency and production build); the full isolated stack-smoke wrapper passed from image build
through migration downgrade/upgrade round-trip, `26` real-service integration tests and `1` live
Chromium test. The exact disposable resources were removed and verified absent. CP6 hosted CI after
an explicitly approved push and explicit owner closure review remain outstanding. Phase 6 is not
complete until those gates and the owner review pass.

## Phase 6 — Experiments, model registry and deletion

Complete experiment history and comparisons, model registration, version metadata, downloadable
model bundles and the confirmed-cascade deletion experience for experiments, models and versions.
Ensure database state and storage cleanup remain consistent and auditable.

The [Phase 6 model-registry plan](phase-6-model-registry-plan.md) was reviewed and approved on
2026-12-28. P6-CP1 through P6-CP4 are owner-approved, committed and pushed. P6-CP1 delivered the
owner-scoped experiment comparison API; hosted CI run #96 passed all jobs. P6-CP2 delivered run
selection and the task-specific comparison UI. P6-CP3 delivered persistent model registration and
immutable version metadata; its final follow-up passed hosted CI run #111 across all three jobs.
P6-CP4 adds verified ZIP bundle downloads and the Models registry list/detail/version workflows,
including registration from Experiments history. It was owner-approved, pushed, and its final
follow-up passed hosted CI run #114 across all three jobs. P6-CP5 adds owner-scoped confirmed
deletion for experiments, models and versions, extends dataset cascades to registered model copies,
and exposes the full impact in the confirmation UI. It was owner-approved and pushed; hosted CI run
#115 passed all three required jobs. P6-CP6 is in local implementation and remains uncommitted. Its
repository gate passed (`550` Python tests, `64` frontend tests, Ruff, mypy, TypeScript, ESLint,
Prettier, OpenAPI consistency and production build); isolated PostgreSQL/Redis/worker integration
passed `26` tests, corrected live Chromium passed `1` test, and the migration downgrade/upgrade
round-trip passed repeatedly. The full isolated stack-smoke wrapper subsequently passed all stages,
including `26` real-service integration tests and `1` live Chromium test, then removed and verified
absence of its exact disposable resources. CP6 hosted CI after an explicitly approved push and owner
closure review remain outstanding. Phase 6 is not closed. See the Phase 6 plan for its complete
end-to-end and failure/concurrency acceptance requirements.

**Acceptance:** tests cover ownership boundaries, comparison data, immutable version metadata,
bundle contents and hashes, deletion impact, blockers, stale confirmation, cache invalidation and
eventual file purge. See [ADR-0008](adr/0008-deletion-by-confirmed-cascade.md).

## Phase 7 — Deployments and inference API

Add deployment lifecycle and API-key creation, show-once responses, HMAC-SHA-256 key hashing with
`API_KEY_PEPPER`, revocation and rotation. Serve one-record predictions in the API process with
bounded concurrency, body/string-size checks, a bounded artifact cache and separate queue/load/
prediction deadlines.

**Acceptance:** tests cover key secrecy, HMAC derivation, rotation and grace-period capacity,
revocation, request size, concurrency saturation, cache behavior, artifact-load timeout and
prediction timeout with their distinct error codes. See
[ADR-0002](adr/0002-inference-hosting-and-api-keys.md).

## Phase 8 — Deferred framework decision

Do not add PyTorch or Hugging Face dependencies as speculative infrastructure. At the Phase 8
checkpoint, define the exact task types, input formats, model constraints and CPU/GPU requirements
before deciding whether to add a tabular PyTorch MLP, Hugging Face text classification, both or
neither. The scikit-learn + optional XGBoost MVP does not depend on this expansion.

**Acceptance:** a new owner-approved ADR specifies the supported tasks and tests before any
framework adapter or heavyweight dependency is implemented. See
[ADR-0010](adr/0010-pytorch-and-hugging-face-deferred.md).

## Phase 9 — End-to-end MVP acceptance and hardening

Prove the full 16-step workflow against real services and the browser: account creation and login,
dataset upload and exploration, target/preprocessing/algorithm selection, asynchronous training
and monitoring, evaluation and comparison, model registration/download, deployment and prediction.
Close operational gaps, verify resource limits and backup/recovery procedures, and review the
security and deployment posture before calling the MVP ready.

**Acceptance:** one automated end-to-end path covers the agreed workflow, negative cases and
ownership boundaries. See [ADR-0014](adr/0014-mvp-scope.md). Passing Phase 1 or CI alone is not
production readiness.

## Change control

The roadmap is constrained by the accepted ADRs and the MVP scope. New infrastructure, features
outside the MVP, or changes to accepted security/data contracts require an explicit decision and
an updated ADR before implementation. Checkpoints are completed one at a time; after each one,
work stops for owner review.
