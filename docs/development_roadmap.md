# Development roadmap

This roadmap follows the accepted decisions in [docs/adr/](adr/README.md). A phase is complete
only when its implementation, acceptance checks and owner review are recorded in
[PROGRESS.md](../PROGRESS.md). A planned feature or an accepted ADR is not a completed feature.

## Release mapping

| Phase | Intended release | Release state                            |
| ----- | ---------------- | ---------------------------------------- |
| 7     | —                | Complete and formally closed; no release |
| 8     | `v0.9.0-beta`    | Planned self-hosted beta                 |
| 9     | `v1.0.0`         | Planned stable release                   |

Phase 7 is a completed product milestone, not a release version. It was formally closed on
2026-12-31 after all six checkpoints were pushed and CI-verified. Phase 8 prepares the self-hosted
application and repository for a `v0.9.0-beta` release. Phase 9 is the stable `v1.0.0` release gate.
Neither release has been tagged or published. The license, security, history and governance checks
must be completed before publishing the beta; the stable release also requires the full end-to-end
acceptance and operational hardening described in Phase 9.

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

**Goal:** turn a reviewed Phase 4 experiment configuration into a reproducible model training run.
Phase 5 establishes the estimator catalog and framework-independent train/evaluate pipeline, then
adds durable asynchronous execution, user-visible monitoring and a verifiable model-artifact format.
The ML package remains independent of FastAPI, SQLAlchemy, Celery and Redis. PostgreSQL is the source
of truth for job state; Celery transports work to a dedicated training queue isolated from ingestion.

### Checkpoint sequence

| Checkpoint | Scope                                          | Delivered outcome                                                                                                                                                              | Final state                                      |
| ---------- | ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------ |
| P5-CP1     | Algorithm catalog and estimator construction   | Typed catalog of 14 classification/regression estimators, option validation, explicit task and matrix compatibility, deterministic construction and optional XGBoost handling. | Owner-approved and pushed (`c53646a`)            |
| P5-CP2     | Framework-independent training and evaluation  | Reuses Phase 4 preparation, fits preprocessing and estimators only on training rows, and computes task/partition-specific metrics and supported curves.                        | Owner-approved and pushed (`43f6108`)            |
| P5-CP3     | Safe model artifacts and compatibility gate    | skops-only serialization, fixed trust allowlist, manifest/digest/version checks, structural validation and prediction round trips across the supported compatibility matrix.   | Owner-approved and pushed (`8acf563`)            |
| P5-CP4     | Durable training jobs and admission API        | Owner-scoped job persistence, migration, validated submission, resource/queue admission and transactional dispatch intent.                                                     | Owner-approved and pushed (`2376317`)            |
| P5-CP5     | Training worker lifecycle and monitoring API   | Dedicated worker execution, atomic claims, heartbeat/recovery, bounded retries, cancellation boundaries, stage transitions, artifacts and incremental logs.                    | Owner-approved and pushed (`450c579`, `e17376a`) |
| P5-CP6     | Frontend workflow and Phase 5 integration exit | Authenticated experiment-to-training flow, live status/evaluation UI and end-to-end real-service integration.                                                                  | Owner-approved and pushed (final `b5bc132`)      |

### Implemented workflow and execution contracts

- The catalog contains seven classification and seven regression estimators: Logistic Regression,
  Decision Tree, Random Forest, Gradient Boosting, SVC, KNN and optional XGBoost for classification;
  Linear Regression, Ridge, Lasso, Decision Tree, Random Forest, Gradient Boosting and optional
  XGBoost for regression. Unsupported options, tasks, dependencies and dense/sparse combinations are
  rejected explicitly; runtime-controlled seed and parallelism values are not accepted from users.
- Training reuses the immutable ready Parquet snapshot and Phase 4 experiment configuration. Imputers
  and encoders are fitted on training rows only; validation and test partitions use the fitted
  transformations. The estimator is fitted on the transformed training partition. Classification
  and regression metrics are task-specific, finite and based on actual predictions.
- PostgreSQL owns job state and history. Celery uses a dedicated `training` queue, separate from
  ingestion. Atomic job claims, late acknowledgements, a heartbeat lease, stale-job recovery,
  bounded time/memory/queue admission and safe cancellation boundaries protect execution. The UI
  polls active jobs and retrieves logs incrementally; progress is shown only when the estimator
  reports real iterations.
- The fitted preprocessing pipeline and estimator are saved together using skops only. A fixed
  code-owned trust allowlist and manifest record the artifact format, algorithm/task, preprocessing
  contract, dependency versions, size and SHA-256 digest. Save/load checks validate structure,
  trusted types and prediction round trips; pickle/joblib fallbacks are prohibited.

### Acceptance and closure

Acceptance covers every offered catalog entry and its compatibility rules, deterministic training,
training-only preprocessing, held-out evaluation, authenticated owner-scoped job operations, queue
isolation, worker loss/retry/cancellation, stage and log cursors, artifact tampering and safe
round-trip loading. The final Phase 5 implementation passed the local repository quality gate and
real PostgreSQL/Redis/worker plus browser integration. Hosted GitHub Actions run #68 passed Backend
quality, Frontend quality and Compose integration. Phase 5 was formally closed by the owner on
2026-12-27. The detailed contracts and checkpoint evidence are in the
[Phase 5 training plan](phase-5-training-plan.md) and [PROGRESS.md](../PROGRESS.md).

Governing decisions: [ADR-0003](adr/0003-ingest-and-training-workers.md),
[ADR-0004](adr/0004-artifact-format-skops.md),
[ADR-0005](adr/0005-preprocessing-contract-and-matrix-format.md),
[ADR-0006](adr/0006-live-updates-by-polling.md),
[ADR-0007](adr/0007-scope-readings.md), and
[ADR-0009](adr/0009-resource-limits-and-global-protection.md).

## Phase 6 — Experiments, model registry and deletion

**Goal:** complete the model-development lifecycle after a training run. Phase 6 adds durable
experiment comparison, model registration and immutable version history, portable model export, and
safe deletion across runs, models, versions and datasets. Database references, private files, quota
accounting and asynchronous cleanup must remain consistent even when a worker is interrupted or a
delete needs retrying.

### Checkpoint sequence

| Checkpoint | Scope                                               | Delivered outcome                                                                                                                                                              | Final state                                                               |
| ---------- | --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------- |
| P6-CP1     | Experiment comparison contract and API              | Owner-scoped comparison of two to four successful runs, strict evaluation-context compatibility, task-specific metrics and private bounded responses.                          | Owner-approved, committed and pushed; hosted CI run #96 passed.           |
| P6-CP2     | Experiment history and comparison UI                | Select compatible completed runs from history and inspect task-specific metrics, shared evaluation context and configuration differences.                                      | Owner-approved, committed and pushed.                                     |
| P6-CP3     | Registry persistence, registration and metadata API | `Model` and immutable `ModelVersion` persistence, owner-safe APIs, independent verified artifact copies, provenance, quota accounting and concurrency-safe version allocation. | Owner-approved, committed and pushed; final follow-up CI run #111 passed. |
| P6-CP4     | Bundle export and registry UI                       | Models list/detail/version history, registration from successful runs, immutable version append and verified portable ZIP download.                                            | Owner-approved, committed and pushed; final follow-up CI run #114 passed. |
| P6-CP5     | Confirmed deletion and storage lifecycle            | Signed impact/confirmation flows for runs, models and versions; dataset cascade extension, artifact journaling, worker purge and reconciliation protection.                    | Owner-approved and pushed; hosted CI run #115 passed.                     |
| P6-CP6     | Integration and Phase 6 exit                        | Full real-service comparison → registration → version → bundle → confirmed deletion path, negative/concurrency coverage and migration downgrade/upgrade round-trip.            | Owner-approved and pushed (`2d618e4`); hosted CI run #116 passed.         |

### Implemented workflow and data contracts

- One `TrainingJob` is one experiment run. Phase 6 reuses its durable identity, configuration,
  evaluation and artifact references; it does not introduce a duplicate Experiment table or a
  Projects/grouping layer. Run history remains owner-scoped and can reopen the saved setup.
- Comparisons accept two to four distinct successful runs. They must share the same immutable dataset
  version, task, target, split percentages, random seed, stratification, duplicate-removal setting and
  pre-split row-selection operations. Algorithm, parameters, selected features and train-fitted
  transformations can differ and are returned as comparison context. Test metrics are primary;
  train/validation metrics are contextual, missing metrics remain absent, and classification and
  regression metrics are not mixed.
- A `Model` is an owner-owned logical registry entry. Each `ModelVersion` is monotonically numbered
  and immutable, retaining source-run provenance, evaluation snapshot, artifact digest/size and
  dependency metadata. Registration verifies the source skops artifact and manifest, creates an
  independent version-specific artifact/manifest copy, and accounts for those bytes in the owner's
  storage quota. Model name/description can change; a published version cannot.
- A downloaded version bundle contains exactly `model.skops`, `manifest.json`, `requirements.txt` and
  `predict.py`. The API re-verifies the artifact and manifest, uses fixed safe-loading policy, bounded
  temporary storage and private/no-store response headers. The example predicts from raw feature
  values without pickle/joblib.
- Deletion requires an owner-visible impact preview and a short-lived signed confirmation bound to
  the owner, resource and impact fingerprint. Stale previews require review again; queued/running work
  blocks unsafe deletion. Deleting a run removes its registered versions but leaves the logical model
  entry; deleting a version preserves its model and source run; deleting a model removes its versions;
  deleting a dataset includes derived runs and registered versions. File keys are journaled
  transactionally, retried by the worker, and protected by reconciliation while referenced. Quota
  accounting follows the database resource lifecycle.

### Acceptance and closure

Acceptance covers owner isolation, comparison fairness and missing metrics, immutable provenance and
version metadata, concurrent version allocation, artifact/manifest tampering, portable ZIP members
and hashes, quota exhaustion/release, signed and stale deletion confirmations, active-work blockers,
cascades, worker purge retry and orphan preservation. The final CP6 run also proves two actual
worker-produced training runs, comparison-context rejection, model registration and version append,
bundle download, confirmed deletion and migration downgrade/upgrade without loss of seeded owner data.

The final repository gate passed (`550` Python tests, `26` deselected; `64` frontend tests, plus
format/lint/type/OpenAPI/build checks). Ordinary Playwright passed `11` tests with one opt-in live
test skipped; the separate live Chromium flow passed. Isolated PostgreSQL/Redis/worker integration
passed `26` tests, and the migration round-trip passed. The full isolated stack-smoke wrapper passed
and its disposable resources were verified removed. Hosted GitHub Actions run #116 passed Backend
quality, Frontend quality and Compose integration for commit
`2d618e46b3f2480b55240b81846f4f196c231110`. The owner formally closed Phase 6 on 2026-12-30.

Phase 6 was approved on 2026-12-28 and closed on 2026-12-30. It does not include deployment, API-key
management or online inference; those remain Phase 7. Governing decisions include
[ADR-0004](adr/0004-artifact-format-skops.md),
[ADR-0007](adr/0007-scope-readings.md),
[ADR-0008](adr/0008-deletion-by-confirmed-cascade.md),
[ADR-0009](adr/0009-resource-limits-and-global-protection.md),
[ADR-0011](adr/0011-development-and-verification-protocol.md), and
[ADR-0014](adr/0014-mvp-scope.md). The full contract and checkpoint record is in the
[Phase 6 model-registry plan](phase-6-model-registry-plan.md) and [PROGRESS.md](../PROGRESS.md).

## Phase 7 — Deployments and inference API

**Status:** **Complete and formally closed on 2026-12-31.** P7-CP1 through P7-CP6 are owner-approved,
committed, pushed and CI-verified. Phase 7 has no separate release version; the next planned release
is the Phase 8 `v0.9.0-beta`.

**Goal:** turn an immutable registered model version into a managed, API-accessible deployment.
The MVP serves single-record predictions inside the FastAPI process, protected by deployment-scoped
API keys, a bounded verified-artifact cache, bounded concurrency, request limits and independent
queue/load/prediction deadlines.

### Checkpoint sequence

| Checkpoint | Scope                                                                               | Current state                          |
| ---------- | ----------------------------------------------------------------------------------- | -------------------------------------- |
| P7-CP1     | Deployment persistence and owner-scoped management API                              | Owner-approved, pushed and CI-verified |
| P7-CP2     | API-key generation, HMAC storage, show-once delivery, revocation and grace rotation | Owner-approved, pushed and CI-verified |
| P7-CP3     | Safe inference runtime, verified artifact cache and resource guards                 | Owner-approved, pushed and CI-verified |
| P7-CP4     | Deployment activation and public one-record prediction API                          | Owner-approved, pushed and CI-verified |
| P7-CP5     | Deployment and API-key frontend                                                     | Owner-approved, pushed and CI-verified |
| P7-CP6     | Real-service integration, security/negative coverage and Phase 7 exit               | Owner-approved, pushed and CI-verified |

The checkpoint contracts and verification gates are in the
[Phase 7 deployment plan](phase-7-deployment-plan.md). Phase 7 was formally closed by the owner on
2026-12-31. Final integration work passed the local isolated real-service and browser checks; hosted
CI run #216 passed Backend quality, Frontend quality and Compose integration, and documentation-only
run #217 passed all three jobs for the Phase 7 closure record.

**Acceptance:** tests cover key secrecy and HMAC derivation, rotation and grace-period capacity,
revocation, owner/deployment key isolation, request size, concurrency saturation, cache behavior,
activation self-check, artifact-load timeout and prediction timeout with their distinct error codes.
The full lifecycle and deletion cascades passed against real services before Phase 7 closed.
See [ADR-0002](adr/0002-inference-hosting-and-api-keys.md) and
[ADR-0008](adr/0008-deletion-by-confirmed-cascade.md).

## Phase 8 — Self-hosted beta and open-source readiness

**Release target:** `v0.9.0-beta`.

Prepare the self-hosted application and repository for a public beta. The beta should be straightforward
to clone, configure and run with Docker Compose, with accurate quickstart and operator documentation,
persistent data, backup/restore guidance, migration/update instructions, security and dependency
review, an explicit open-source license, contribution/security/community policy, a clean secret/history
audit, protected contribution workflow and tagged release process. Phase 8 also resolves the deferred
ML framework decision; do not add PyTorch or Hugging Face dependencies as speculative infrastructure.
Define the exact task types, input formats, model constraints and CPU/GPU requirements before deciding
whether to add a tabular PyTorch MLP, Hugging Face text classification, both or neither. The
scikit-learn + optional XGBoost MVP does not depend on this expansion.

### Checkpoint sequence

| Checkpoint | Scope                                                                                     | Current state                                                      |
| ---------- | ----------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| P8-CP1     | One-command self-hosted Compose runtime and production frontend reverse proxy             | Owner-approved, pushed and CI-green                                |
| P8-CP2     | License, contribution/security/community policy, history audit and repository protections | Owner-approved, pushed and CI-green                                |
| P8-CP3     | Backup/restore, upgrade/migration and operator runbooks                                   | Complete; merged as `b1144d7`; live Docker drill and CI passed     |
| P8-CP4     | Beta release gate, version synchronization, tag and release automation                    | Complete; merged as `5f9363d`; CI runs #228 and #229 passed        |
| P8-CP5     | ML-framework scope and task-contract decision                                             | Complete; direct-pushed as `b72c0ea`; CI runs #231 and #232 passed |
| P8-CP6     | Final beta-readiness rehearsal and release-candidate assessment                           | Complete; candidate `2636f21` passed local gates and hosted CI     |

P8-CP1 builds the React production assets into an unprivileged Nginx image, serves the SPA and
proxies same-origin `/api/*` requests to FastAPI over a dedicated trusted-proxy network. The normal
operator path is `docker compose up --detach --build`; compute, database and storage are supplied by
the operator. The frontend binds to loopback by default. Its implementation and local verification
are recorded in [PROGRESS.md](../PROGRESS.md); it is not part of the already-closed Phase 7 exit gate.

P8-CP2 is owner-approved and pushed in one combined commit, `f8b72db`; hosted GitHub Actions run
#53031008658 passed all three required jobs. The Apache-2.0 license, contribution/conduct/security
policies, dependency notices and license inventory are present. GitHub private vulnerability
reporting, secret scanning, push protection, Dependabot alerts and security updates are enabled;
Dependabot alert #1 for `minimatch` is fixed after the lockfile patch. Gitleaks scanned 319 commits,
including 21 formerly unreachable commits; four synthetic test/configuration matches were reviewed
and allowlisted, and repeat history and working-tree scans reported no unresolved findings. Main branch protection allows direct pushes for owner-approved checkpoint changes while retaining
all three required CI checks and linear history; force pushes and branch deletion remain disabled.
Pull requests are optional, and review conversations must be resolved when they are used. See [PROGRESS.md](../PROGRESS.md)
for the audit and hosted validation details.

P8-CP3 adds a coordinated PostgreSQL dump and application-storage archive, SHA-256 manifest
verification, a guarded restore that resets Redis and reapplies the checked-out Alembic migrations,
pre-upgrade backup automation and an operator recovery runbook. The full PowerShell backup, restore
and upgrade workflows were exercised against isolated Docker resources; database and storage state
were restored, Redis was cleared, and the application returned healthy. The compatibility follow-up
was included in PR #2 and squash-merged as `b1144d7`. GitHub Actions run #226 passed Backend quality,
Frontend quality and Compose integration. The normal development volumes were left untouched. See
[PROGRESS.md](../PROGRESS.md) for the detailed verification record.

P8-CP4 establishes `VERSION` as the canonical release version, synchronizes Python PEP 440 and npm
metadata, validates release tags against all package manifests, and makes the existing CI workflow
reusable by a tag-triggered GitHub Release workflow. The release workflow creates a GitHub prerelease
with generated notes only after version validation and the full CI suite pass. PR #3 was squash-merged
to protected `main` as `5f9363d`; hosted CI runs #228 and #229 passed Backend quality, Frontend quality
and Compose integration, and GitGuardian passed. No tag or public release was created. The checkpoint
is complete; see the [Phase 8 release plan](phase-8-release-plan.md) and `PROGRESS.md` for evidence.

P8-CP5 resolves the framework question deferred by ADR-0010. The owner accepted ADR-0015 on
2027-01-02: keep PyTorch MLP and Hugging Face text classification out of `v0.9.0-beta` and revisit
only after beta feedback and a reproducible benchmark justify the added complexity. No framework
code, dependency or artifact-format change was introduced. The decision was direct-pushed to `main`
as `b72c0ea`; hosted runs #231 and #232 passed Backend quality, Frontend quality and Compose integration.
See [the ML-framework plan](phase-8-ml-framework-plan.md) and ADR-0015.

P8-CP6 completed on 2027-01-02 against candidate `2636f215e8b570db0038c621f7b33103f0e4de03`.
A clean clone passed the full local verification gate, the real-service integration and live
Chromium lifecycle, the migration downgrade/upgrade round-trip, storage persistence across service
restart, and isolated backup/restore/upgrade rehearsals. The backup manifests and SHA-256 digests
were checked; restore completed with Redis cleanup and healthy services. The CP6 upgrade invocation
was already up to date (`git pull --ff-only` made no source change), so it verified the no-op upgrade,
image rebuild and restart path rather than a new code transition. Hosted Actions runs #236 and #237
passed Backend quality, Frontend quality and Compose integration on the same candidate SHA. See the
[Phase 8 beta-readiness report](phase-8-beta-readiness-plan.md) and `PROGRESS.md` for exact evidence.

No release blocker was found for the documented self-hosted beta scope. Production hardening remains
explicitly out of scope for `v0.9.0-beta`: public HTTPS ingress, secure-cookie/proxy configuration,
host and secret management, monitoring, capacity review, audit logging, MFA/account recovery,
malware scanning and storage encryption must be assessed before exposing the app to untrusted users.
CP6 does not create a tag or publish a GitHub Release. The owner must separately approve `v0.9.0-beta`.
The framework decision is recorded in owner-approved
[ADR-0015](adr/0015-ml-framework-scope-and-task-contract.md) before any adapter or heavyweight
dependency is implemented. See [ADR-0010](adr/0010-pytorch-and-hugging-face-deferred.md) and the
[Phase 8 ML-framework plan](phase-8-ml-framework-plan.md).

## Phase 9 — Stable 1.0 release and MVP hardening

**Release target:** `v1.0.0`.

Promote the beta to the first stable self-hosted release. This phase completes the agreed end-to-end
MVP acceptance and hardening work: prove the full 16-step workflow against real services and the
browser, review resource limits on representative host hardware, exercise backup and recovery,
and address the prioritized security and usability gaps found during beta use. New model frameworks
remain conditional on the Phase 8 decision and must not be added merely to increase the dependency list.

**Acceptance:** one automated end-to-end path covers the agreed workflow, negative cases and
ownership boundaries; stable-release security, backup/recovery and operational checks are owner-
reviewed; all release CI gates pass; and the owner explicitly approves `v1.0.0`. See
[ADR-0014](adr/0014-mvp-scope.md). Passing Phase 1 or CI alone is not production readiness.

## Change control

The roadmap is constrained by the accepted ADRs and the MVP scope. New infrastructure, features
outside the MVP, or changes to accepted security/data contracts require an explicit decision and
an updated ADR before implementation. Checkpoints are completed one at a time; after each one,
work stops for owner review.
