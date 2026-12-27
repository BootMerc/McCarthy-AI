# Phase 5 — Training, monitoring and safe artifacts

**Status:** Phase 5 is complete and was formally closed by the owner on 2026-12-27. P5-CP1 through
P5-CP6 are owner-approved and pushed. The final CP6 GitHub Actions run (#68) passed all three jobs.
Phase 4 was owner-approved and closed on 2026-12-24.

**Governing decisions:** [ADR-0003](adr/0003-ingest-and-training-workers.md),
[ADR-0004](adr/0004-artifact-format-skops.md),
[ADR-0005](adr/0005-preprocessing-contract-and-matrix-format.md),
[ADR-0006](adr/0006-live-updates-by-polling.md),
[ADR-0007](adr/0007-scope-readings.md),
[ADR-0009](adr/0009-resource-limits-and-global-protection.md), and
[ADR-0011](adr/0011-development-and-verification-protocol.md).

## 1. Goal and boundary

Phase 5 turns a reviewed Phase 4 experiment configuration into a reproducible model training run.
It establishes a supported estimator catalog, fits and evaluates models asynchronously, exposes
durable job state and incremental logs, and saves the preprocessing pipeline and estimator as one
verifiable artifact.

The machine-learning package remains independent of FastAPI, SQLAlchemy, Celery and Redis. The
training worker runs on the dedicated `training` queue; PostgreSQL remains the source of truth for
job state and Celery's result backend remains disabled. The training worker is isolated from the
ingestion worker. Training admission and execution must enforce the configured queue, per-user,
memory and time limits before and during work.

Phase 5 does not add experiment history/comparison or model registration (Phase 6), deployment or
the inference API (Phase 7), or speculative PyTorch/Hugging Face infrastructure (Phase 8).

## 2. Checkpoint sequence

| Checkpoint | Scope                                             | Exit gate                                                                                                                                                                                                            | Status                                                           |
| ---------- | ------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| P5-CP1     | Algorithm catalog and estimator construction      | 14 task-specific estimators are described by one typed catalog; option validation, task matching, dense/sparse restrictions, optional dependency handling, deterministic construction and estimator smoke tests pass | Owner-approved and pushed (`c53646a`)                            |
| P5-CP2     | Framework-independent train/evaluate pipeline     | Phase 4 preparation is reused without leakage; the estimator is fitted only on training rows; validation/test metrics and supported curves are deterministic and tested for classification and regression            | Owner-approved and pushed (`43f6108`)                            |
| P5-CP3     | Safe model artifact module and compatibility gate | skops-only save/load, fixed allowlist, manifest, hashes, library-version checks, structural validation and prediction round trips pass the catalog/preprocessing compatibility matrix                                | Owner-approved and pushed (`8acf563`)                            |
| P5-CP4     | Durable training jobs and admission API           | Migration, owner-scoped jobs, validated submission, memory and per-user/global queue admission, transactional dispatch intent, deletion protection and real-service API tests pass                                   | Owner-approved and pushed (`2376317`)                            |
| P5-CP5     | Training worker lifecycle and monitoring API      | Atomic claims, heartbeat leases, bounded retries, worker-loss recovery, cancellation boundaries, stage transitions, artifacts and cursor logs pass real-service tests                                                | Owner-approved and pushed (`450c579`, `e17376a`)                 |
| P5-CP6     | Frontend workflow and Phase 5 integration exit    | Authenticated experiment-to-training browser flow, live monitoring/polling, artifact lifecycle and negative/ownership/resource cases pass the complete integration gate                                              | Owner-approved and pushed (21 one-file commits; final `b5bc132`) |

Checkpoints are implemented in order. Each checkpoint stops for owner review before the next begins;
approval of this plan does not pre-approve later checkpoint implementation. No commit or push is
made without the owner's instruction.

## 3. Accepted execution contracts

### Algorithm catalog

- The MVP catalog contains seven classification estimators and seven regression estimators: Logistic
  Regression, Decision Tree, Random Forest, Gradient Boosting, SVC, KNN and XGBoost for classification;
  Linear Regression, Ridge, Lasso, Decision Tree, Random Forest, Gradient Boosting and XGBoost for
  regression.
- The catalog is data-driven and lives in `mccarthy_ml`; the API and frontend consume catalog data
  rather than duplicating estimator-specific rules.
- Only explicitly declared options are accepted. Unknown options, wrong types, invalid ranges,
  task mismatches, unavailable optional dependencies and matrix incompatibilities are rejected
  before training is queued.
- XGBoost remains an optional dependency. It is reported unavailable when its extra is not installed;
  there is no silent fallback to another estimator.
- Randomness and parallelism are supplied by the training runtime, not trusted from user parameters.
- Dense/sparse support and conditional restrictions follow ADR-0005. Compatibility rules are catalog
  metadata and are executable, not informal UI-only hints.

### Training and evaluation

- The training path uses the immutable ready Parquet snapshot and the reviewed Phase 4 configuration.
- Dataset-level cleaning, target-row removal, split semantics and preprocessing fit order remain
  exactly as specified by ADR-0005. Imputers and encoders are fitted on training rows only; that same
  fitted preprocessing is applied to training, validation and test partitions.
- The estimator is fitted on the transformed training partition only. Validation is used only where
  a supported algorithm explicitly needs it; test metrics remain held out for final evaluation.
- Metrics and curves are task-specific, finite, bounded and derived from actual predictions. The
  system must not invent percentages or progress values.

### Jobs, workers and monitoring

- PostgreSQL is authoritative for job state. Celery transports task messages only; its result backend
  remains disabled.
- A worker claims a queued job with one atomic conditional update. Late acknowledgements, prefetch 1,
  a heartbeat lease and stale-job recovery prevent duplicate execution after redelivery or worker loss.
- Training is isolated on the `training` queue. A long training run must not delay ingestion.
- Time, queue count, per-user running jobs, training memory and worker concurrency use ADR-0009
  settings. Admission estimates memory before queueing; worker-side checks revalidate critical limits.
- Cancellation is honored only at defined safe boundaries. Terminal states are stable and idempotent.
- The UI polls queued/running jobs every 1–2 seconds and stops at a terminal state. Logs use an
  incremental cursor; progress percentages are shown only when an estimator reports real iterations.

### Artifacts

- Persist the fitted preprocessing pipeline and estimator together so inference reproduces training
  transformations. The only serializer is skops; pickle-family serializers and unsafe fallbacks remain
  prohibited by the repository's Ruff rule.
- A fixed code-owned trust allowlist is used. Save-time verification checks untrusted types, reloads
  the artifact through that allowlist, validates the pipeline structure and compares predictions.
- The manifest records artifact format, algorithm identity, task, preprocessing contract, library
  versions, trusted component types, file size and SHA-256. Load-time checks verify the digest,
  versions, approved structure and allowlist before prediction.
- The compatibility gate covers every offered estimator and preprocessing combination in dense and
  sparse form where supported, including explicit negative cases. Any unsupported combination is
  rejected and named; no fallback serializer is permitted.

## 4. P5-CP1 — Algorithm catalog and estimator construction

### Scope

- Add the 14 task-specific estimator definitions to `ml_engine` as immutable catalog metadata.
- Declare each estimator's stable ID, task type, display name, supported user parameters, defaults,
  types, choices and numeric bounds.
- Encode the ADR-0005 dense/sparse rules in catalog metadata and reject known incompatible options
  before estimator construction.
- Validate task type, unknown parameters, types, finite numeric values, bounds and optional
  dependencies. Do not accept runtime-only `random_state` or `n_jobs` from the user.
- Construct estimators through an explicit class allowlist. Inject the run seed and bounded worker
  parallelism from trusted runtime arguments only when the estimator supports them.
- Keep XGBoost import lazy and optional. The catalog identifies its availability; selecting it without
  the optional package raises a stable, actionable error rather than substituting another estimator.
- Add dense and sparse estimator smoke tests for every installed catalog entry and negative tests for
  task mismatch, unsupported options, invalid values and ADR-0005 sparse restrictions.

### Observed local verification

- `uv run pytest ml_engine/tests/test_algorithms.py -q`: 33 passed.
- `scripts/verify.ps1 -SkipE2E`: passed. The default Python suite reported 393 passed and
  22 integration tests deselected; Ruff format/check, mypy (33 source files), frontend Prettier,
  ESLint, TypeScript, OpenAPI consistency, 46 Vitest tests, production build, Compose config and
  `git diff --check` passed.
- `npm run test:e2e`: 9 passed, 1 skipped. The skipped test is the `@live` flow and requires the
  dedicated real-service stack; it was not run for this ML-only checkpoint.
- All 12 installed estimators fitted and predicted with both dense and sparse inputs. The two
  XGBoost entries were detected as unavailable because the optional package is not installed.
- The production build retains the existing non-blocking Vite chunk-size advisory (545.77 kB JS,
  161.69 kB gzip). Hosted GitHub Actions were not run. No dependency or lockfile changes were needed.

### Out of scope

No API routes, database migration, training-job persistence, queue submission, Celery task, model fit
workflow, evaluation endpoint, artifact serialization or frontend changes are included in CP1.

### Exit criteria

- Exactly 14 unique estimator IDs exist: seven classification and seven regression entries.
- The catalog and builder import without importing any backend/web framework.
- Every installed catalog estimator constructs and fits in a dense smoke test; sparse smoke tests pass
  for advertised-compatible configurations.
- Unknown IDs, unavailable optional packages, wrong tasks, unknown options, invalid types/ranges and
  sparse incompatibilities produce stable domain errors.
- Random state and `n_jobs` are runtime-controlled, and same-seed supported estimators are repeatable.
- Ruff, mypy and the relevant ML-engine tests pass; no unrelated lockfile or dependency changes occur.

## 5. P5-CP2 — Framework-independent training and evaluation

### Scope and implementation

- Add `mccarthy_ml.training.run_training_evaluation` without importing the API, database, Celery,
  Redis or filesystem services. The input is the in-memory frame and the same typed Phase 4
  `ExperimentPreviewConfig` used by the preparation preview.
- Reuse Phase 4's configuration validation, dataset-level duplicate/target/drop-row cleanup,
  deterministic split and memory/category checks. The preview and training paths share the same
  partition builder and per-feature imputer/encoder factory.
- Construct a fitted `ColumnTransformer` and estimator inside one scikit-learn `Pipeline`. Numeric
  and categorical transformations retain the Phase 4 order; dense/sparse output is enforced at
  inference as well as during fit. The fitted pipeline keeps preprocessing and estimator together
  for the CP3 artifact boundary.
- Fit imputation statistics, encoders and estimator on training rows only. Compute train, validation
  and test metrics from actual predictions; validation is not used for fitting or early stopping in
  this checkpoint. Held-out transformations and predictions run in bounded batches (256 rows by
  default; supported batch size 1–4096).
- Classification metrics: accuracy, macro precision, macro recall and macro F1; binary ROC-AUC and
  bounded ROC/precision-recall curves use probability or decision scores. Multiclass macro
  one-vs-rest ROC-AUC is emitted only when the estimator supplies genuine class probabilities.
  Confusion matrices include the estimator's class order and any class absent from training.
- Regression metrics: MAE, MSE, RMSE and R² when the partition has at least two rows. Test-only
  actual-versus-predicted and residual-versus-predicted curves are capped at 200 points. Binary
  classification test curves are capped at 101 points. Unsupported curves are omitted rather than
  fabricated; all returned metric and curve values are finite.
- `TrainingResult.as_dict()` returns bounded JSON-friendly metrics and curve data while excluding
  the fitted model object. `TrainingResult.fitted_pipeline` exposes the fitted preprocessing/model
  pipeline for the later artifact checkpoint.

### Observed local verification

- Targeted tests: 36 passed across the Phase 4 preview and Phase 5 training modules.
- The training tests fit and evaluate every installed catalog estimator in both dense and sparse
  formats. All 12 installed estimators passed; the two XGBoost entries remain unavailable because
  the optional package is not installed.
- Tests cover reproducibility, training-only imputation, validation/test partition metrics,
  train-only estimator fit, binary SVC decision-score curves, multiclass probability-based AUC,
  regression metrics/curves, sparse inference output, task/option rejection, cleaned-row counts,
  bounded batch sizes and JSON-safe finite results.
- Full repository verification and ordinary Playwright results are recorded in `PROGRESS.md`.
  The real-service `@live` flow and hosted GitHub Actions are not part of this checkpoint.

### Out of scope

No persisted job, database migration/model, API route, Celery task, queue admission, worker lifecycle,
heartbeat/log endpoint, cancellation handling, skops serialization, artifact manifest/allowlist or
frontend workflow is added in CP2.

**Owner approval:** P5-CP2 was approved on 2026-12-24. The implementation and checkpoint
documentation are pushed in `c468f4d` and `43f6108`, respectively.

## 6. P5-CP3 — Safe model artifacts and compatibility gate

### Scope and implementation

- Add `mccarthy_ml.artifacts` with skops as the only serializer. The module has no API, database,
  queue or backend dependency and never falls back to pickle-family formats.
- Define a fixed, code-owned trust allowlist. On save, inspect skops-reported untrusted types and
  reject anything outside that constant list; reload with the fixed list and compare predictions
  before publishing the artifact.
- Validate the fitted pipeline against the catalog algorithm and approved preprocessing structure.
  Only the expected pipeline, column transformer, per-feature imputer/encoder steps, optional sparse
  conversion step and exact catalog estimator are accepted.
- Write a JSON sidecar manifest with schema/format, algorithm/task, matrix format, output feature
  names, artifact size, SHA-256, ML library versions, observed untrusted types and pipeline steps.
  Artifact and manifest writes use temporary files and atomic replacement.
- On load, validate manifest fields, exact installed library versions, artifact size and digest,
  skops untrusted types, fixed trust boundary, catalog estimator identity, pipeline structure and
  feature names before returning the fitted pipeline.
- Add a catalog-driven round-trip gate for every installed estimator in dense and sparse formats,
  plus a preprocessing matrix for the currently exposed numeric missing-value strategies,
  categorical missing-value strategies and one-hot/ordinal encoders. Unsupported sparse ordinal
  configurations are explicitly rejected.

### Compatibility boundary

The current Phase 4 `FeaturePreparation` contract does not expose grouped one-hot encoding or
scalers. They are therefore not silently simulated or treated as supported in this checkpoint.
The CP3 gate covers every preprocessing option currently constructible by the application; the
additional grouped-encoding/scaler combinations named in ADR-0004 must be added to the real
preprocessing contract and gate before those options are offered. XGBoost remains optional and is
not installed in the current verification environment, so its two catalog entries cannot be
round-tripped here.

### Observed local verification

- `uv run pytest ml_engine/tests/test_artifacts.py -q`: 59 passed after final verification.
- The compatibility gate round-trips all 12 installed estimators in dense and sparse formats.
  The two optional XGBoost entries are unavailable in this environment.
- The preprocessing matrix verifies the currently supported numeric and categorical missing-value
  strategies with one-hot and ordinal encoding. All supported combinations round-trip; sparse
  ordinal configurations are rejected by the existing Phase 4 contract.
- Security tests cover manifest tampering, digest mismatch, version mismatch, unexpected trust
  entries, algorithm mismatch, missing manifests and required prediction samples.
- Full repository verification is recorded in `PROGRESS.md`. No dependency or lockfile changes were
  required. Hosted GitHub Actions and the real-service `@live` browser flow are not run for this
  ML-engine checkpoint.

### Out of scope

No API route, database migration, persisted artifact record, worker integration, upload/download
endpoint, artifact retention policy, model registration or frontend workflow is added in CP3.

**Owner approval:** approved by the owner on 2026-12-25; implementation and documentation commits
are pushed (`fd7d018`, `8acf563`).

## 7. P5-CP4 - Durable training jobs and admission API

### Scope and implementation

- Add migration `0005_training_jobs` and the SQLAlchemy `TrainingJob` model with owner and immutable
  dataset-version foreign keys, status/attempt/timestamp constraints, estimator and experiment JSONB
  snapshots, matrix format, estimated memory/budget, train-row and generated-feature metadata, and
  queue/dispatch/heartbeat indexes.
- Add `POST /datasets/{dataset_id}/versions/{version_id}/training-jobs` with a 202 receipt. The
  endpoint reuses the Phase 4 ready-snapshot and preparation preview gate, validates the estimator
  against the catalog and the preview's selected dense/sparse format, expands safe catalog defaults,
  and rejects invalid or unavailable algorithms before creating a record.
- Recheck the selected preparation memory estimate against `TRAIN_MEMORY_BUDGET_MB`. Admission
  serializes per-owner requests with the existing user row lock and global requests with a dedicated
  PostgreSQL advisory transaction lock, then enforces `MAX_QUEUED_JOBS_PER_USER` and
  `MAX_QUEUED_TRAINING_JOBS` before commit.
- The PostgreSQL row is the atomic enqueue/outbox boundary. Redis/Celery publication and runnable
  worker registration remain in CP5, alongside claim/lease/retry behavior; no unregistered task is
  sent to the live training queue in this checkpoint.
- Extend confirmed dataset deletion impact and locking to include queued/running training jobs, so
  a source snapshot cannot be removed while an admitted job still references it.
- Add unit coverage for model constraints, OpenAPI registration, parameter expansion, task mismatch,
  memory boundaries and per-user/global queue admission. Add real-service integration coverage for
  owner privacy, queued persistence, queue caps and deletion blocking; service-backed results remain
  not run until PostgreSQL and Redis are available.

### Out of scope

No model fitting, Celery publication, worker claims, heartbeat, retry/recovery, cancellation API,
monitoring/log endpoints, artifact creation, or frontend job workflow is implemented in CP4. Those
remain P5-CP5 and P5-CP6 work.

### Observed verification

- Full unit suite: `474 passed, 24 deselected`.
- Ruff format check: 98 files already formatted; full Ruff lint passed.
- Strict mypy passed across 35 source files.
- `alembic upgrade head --sql` successfully generated the full migration chain through
  `0005_training_jobs`.
- `scripts/verify.ps1 -SkipE2E` passed: Python unit tests, Ruff, mypy, frontend Prettier/ESLint/
  TypeScript, generated OpenAPI type consistency, 46 Vitest tests, production build, Compose
  configuration validation and `git diff --check`.
- The new PostgreSQL/Redis API integration tests are written but not run in this environment.
- Docker Desktop is unavailable in the current session and no local PostgreSQL (`5432`) or Redis
  (`6379`) listener was reachable; no real-service integration result is claimed.
- Playwright and hosted GitHub Actions were not run for CP4. The production build retains its
  existing non-blocking Vite chunk-size advisory (545.77 kB JS, 161.69 kB gzip).
- No dependency or lockfile changes were made.

**Owner approval:** approved. Implementation commit `d1c37ec`; checkpoint documentation commit
`2376317` is on `main`.

## 8. P5-CP5 — Training worker lifecycle and monitoring API

### Scope and implementation

- Add migration `0006_training_lifecycle` with persisted stages, cancellation intent, JSON evaluation
  results, verified artifact metadata and append-only cursor-addressable training logs. Extend the
  storage-deletion journal to support training-job artifact records.
- Register a durable dispatcher and training execution task. The Beat dispatcher runs on the
  `ingest` queue, reserves due PostgreSQL outbox rows before publishing, and sends executions to the
  dedicated `training` queue. Keep PostgreSQL authoritative and Celery's result backend disabled.
- Claim queued work atomically for the current Celery delivery, enforce per-owner running concurrency,
  and maintain a database heartbeat on a separate thread while estimator fitting is in progress.
- Revalidate the immutable source snapshot, stored preparation config, algorithm parameters, matrix
  format, split dimensions and current worker memory budget before estimator construction. Reuse the
  framework-independent training/evaluation pipeline and perform cancellation checks at stage and
  prediction-batch boundaries.
- Apply bounded exponential retries to transient failures, recover expired worker leases, protect
  against duplicate deliveries and stale completions, and enforce the configured attempt and time
  limits. Terminal states and stage changes are stored in PostgreSQL.
- Save the fitted preprocessing/estimator pipeline using the CP3 skops-only serializer and manifest.
  Commit result metrics and the artifact reference together only after artifact verification and an
  owner storage-quota recheck.
- Expose owner-scoped job detail and cursor-paged logs, plus idempotent cancellation. Queued jobs are
  cancelled immediately; running jobs record cancellation intent and stop only at safe checkpoints.
- Extend dataset deletion impact/confirmation to include model artifacts and their manifests. Keep
  referenced artifacts out of orphan cleanup, and display the artifact category in the deletion
  review.

### Verification evidence

- Full Python suite: `501 passed, 25 deselected`.
- Ruff lint and formatting passed; strict mypy passed across 37 source files.
- Offline Alembic SQL generation passed through `0006_training_lifecycle`.
- `scripts/verify.ps1 -SkipE2E` passed: locked Python workspace and lockfile validation, Ruff,
  mypy, Python tests, frontend Prettier/ESLint/TypeScript, generated OpenAPI type consistency,
  46 Vitest tests, production build, Compose configuration validation and `git diff --check`.
- The isolated Compose stack built and started successfully; PostgreSQL, Redis, API and both workers
  reached healthy status. Alembic completed the real database migration through
  `0006_training_lifecycle`.
- The complete real PostgreSQL/Redis integration suite passed: `25 passed`. This includes actual
  API-mediated dataset upload/ingestion, stale training-lease recovery, duplicate Celery delivery,
  model fitting, skops artifact persistence, status/log polling, retry backoff, queued/running
  cancellation, attempt exhaustion and worker-backed artifact/source-file deletion.
- Live Chromium authentication, dataset upload and experiment-preparation flow passed: `1 passed`
  (`@live`) against the same isolated API and worker stack.
- Hosted GitHub Actions were not run. The production build retains the non-blocking bundle-size
  advisory (545.83 kB JS, 161.72 kB gzip). No dependencies or lockfiles changed.

### Operational boundary

PostgreSQL remains the source of truth; Celery messages are at-least-once transport only. An estimator
fit call is not forcibly interrupted: running cancellation is persisted and applied at the next safe
worker checkpoint. Stale workers cannot update a job after a newer delivery owns its lease.

**Owner approval:** approved and pushed. Implementation commit `450c579`; documentation commit `e17376a`.

## 9. P5-CP6 — Frontend workflow and Phase 5 integration exit

### Scope

- Expose the executable ML catalog through an authenticated API response. Keep estimator options,
  optional-dependency availability, dense/sparse support and parameter restrictions owned by
  `mccarthy_ml`; the browser must not maintain a second estimator compatibility table.
- Add an owner-scoped, paginated list of recent training-job receipts so an authenticated user can
  reopen a run after leaving the wizard.
- Extend the existing experiment wizard from the preprocessing preview into catalog-backed estimator
  selection and parameter entry. Reuse the exact reviewed dataset version and preprocessing request;
  the submission endpoint repeats server-side validation and resource admission before queueing.
- Add a run detail page that polls queued/running job state, displays worker stages and bounded logs,
  requests cancellation, and stops polling after a terminal state. Never invent progress percentages
  or claim that an active estimator fit is forcibly interrupted.
- Display persisted evaluation metrics, confusion matrix and the supported bounded test curves for
  classification/regression. Show artifact availability and size without exposing storage keys or
  introducing model registration/download behavior from Phase 6.
- Extend the isolated Chromium flow to submit a real training job, wait for the worker to evaluate and
  publish the verified artifact, then exercise dataset deletion of the artifact and manifest.
- Retain negative coverage for unavailable algorithms, invalid options, sparse incompatibility,
  queue/memory admission, owner isolation, terminal-state behavior and safe cancellation.

### Implementation and local verification

- Added authenticated `GET /training-jobs/algorithms`, returning the catalog's parameter metadata,
  optional dependency status and matrix compatibility restrictions.
- Added owner-scoped `GET /training-jobs` with bounded pagination and non-cacheable responses.
- Regenerated the frontend OpenAPI types from the FastAPI application.
- Connected the experiment wizard to the catalog and durable submission endpoint. Added the training
  history list and run detail/monitoring/results view, including cancellation and private artifact
  status.
- Preserved nullable numeric estimator defaults such as Decision Tree `max_depth: null` as actual
  `null` submissions; the live Chromium run selects Decision Tree and trains with that default.
- Backend router tests pass: 8 passed. Full frontend unit suite passes: 49 passed across 9 files,
  including wizard submission, training history, live run results, lazy-loaded evaluation curves and
  cancellation UI.
- Full repository verification passed: 503 Python tests, Ruff, strict mypy (37 source files), frontend
  TypeScript/ESLint/Prettier, 49 Vitest tests, OpenAPI consistency, production build, Compose config and
  git diff whitespace checks.
- Isolated real-service verification passed: 25 PostgreSQL/Redis/worker integration tests, including
  all 14 catalog entries, no-store headers, owner-scoped history, foreign-job 404, training execution,
  verified artifact publication and confirmed artifact/manifest cleanup.
- Live Chromium passed: 1 real browser flow covers account registration/login, dataset ingestion,
  preprocessing preview, catalog selection, training submission, worker evaluation, artifact
  publication, dataset deletion and account-security flows. It selects Decision Tree with the
  nullable `max_depth: null` default and verifies the actual ROC chart. The test timeout is 240 seconds;
  the passing run completed in 27.6 seconds.
- The production build's main bundle is 575.69 kB (168.48 kB gzip); the 433.12 kB chart module is
  dynamically loaded only when result curves exist. Vite retains the non-blocking main-chunk advisory.
- Hosted GitHub Actions push run #68 passed Backend quality, Frontend quality and Compose integration.
- All 21 CP6 files were individually committed and pushed to `main`; each commit contains exactly one
  file. The final CP6 commit is `b5bc132`.

**Owner approval:** P5-CP6 was approved on 2026-12-27. All six Phase 5 checkpoints are complete,
verified, committed and pushed. Phase 5 is formally closed. Phase 6 is the next planned phase and
requires its own checkpoint plan and explicit approval before implementation.

## 10. Change control

The accepted ADRs constrain this phase. Changes to preprocessing order, supported algorithms/options,
matrix compatibility, artifact trust, queue semantics, resource admission or monitoring guarantees
require an explicit decision and, where the architecture changes, an amended ADR before implementation.
