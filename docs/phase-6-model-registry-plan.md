# Phase 6 — Experiments, model registry and deletion

**Status:** Phase 6 is complete and was formally closed by the owner on 2026-12-30. P6-CP1 through
P6-CP6 are owner-approved, committed and pushed. The final CP6 commit is
`2d618e46b3f2480b55240b81846f4f196c231110`; hosted GitHub Actions run #116 passed Backend quality,
Frontend quality and Compose integration. See the closure record in Section 6 and the project
[progress record](../PROGRESS.md).

**Governing decisions:** [ADR-0004](adr/0004-artifact-format-skops.md) (safe model artifacts),
[ADR-0005](adr/0005-preprocessing-contract-and-matrix-format.md) (preprocessing contract),
[ADR-0007](adr/0007-scope-readings.md) (no Projects grouping layer),
[ADR-0008](adr/0008-deletion-by-confirmed-cascade.md) (confirmed cascades and file cleanup),
[ADR-0009](adr/0009-resource-limits-and-global-protection.md) (resource limits),
[ADR-0011](adr/0011-development-and-verification-protocol.md) (checkpoint and verification
protocol), and [ADR-0014](adr/0014-mvp-scope.md) (MVP boundaries).

## 1. Goal and boundary

Phase 6 completes the model-development lifecycle after training: users can inspect and compare
completed experiment runs, register a successful run as a reusable model, retain immutable model
versions, download a portable and verifiable model bundle, and delete experiments/models/versions
through the existing confirmed-cascade process. Database records and private storage must remain
consistent when deletion is retried or a worker is interrupted.

Phase 6 does not add deployments, API keys, online inference, batch prediction, hyperparameter
search, cross-validation, model import, teams/sharing, PyTorch, or Hugging Face. Deployments and the
inference API remain Phase 7; the framework decision remains Phase 8. No new grouping layer called
Projects is introduced.

Checkpoints are implemented in order. Approval of this plan authorizes only P6-CP1. After each
checkpoint, work stops for owner review; a checkpoint is not committed or pushed until its evidence
has been reviewed and the owner approves it. Files are committed individually, with one push after
each single-file commit, following the established repository workflow.

## 2. Repository baseline checked before planning

The following is implemented on `main` as of 2026-12-28:

- `TrainingJob` is already the durable owner-scoped record for one submitted training run. It stores
  the immutable dataset-version reference, task and algorithm, effective algorithm parameters,
  experiment/preprocessing configuration, resource estimate, lifecycle state, evaluation result,
  artifact key/size and timestamps.
- `GET /training-jobs` provides a bounded, newest-first owner-scoped run history. The detail endpoint
  exposes the saved setup, metrics, artifact availability and lifecycle state. The Experiments UI
  already lists runs and links to their detail pages; the wizard setup can be reopened from a saved
  run.
- The worker saves the fitted preprocessing pipeline and estimator together through the skops-only
  artifact boundary. A sidecar manifest includes a SHA-256 digest, file size, schema/format,
  algorithm/task, matrix format, transformed features and dependency versions. The worker verifies
  the artifact before publishing its reference on the training-job row.
- Dataset deletion already previews an owner-visible impact, signs a short-lived impact token,
  recomputes the impact under database locks, rejects stale confirmations, blocks active work, and
  writes artifact/source keys to `storage_deletions` in the same transaction as row deletion. The
  ingest worker purges journal entries with retries; orphan reconciliation protects files still
  referenced by database rows.
- `StorageDeletion` already accepts `model_version` and `training_job` source types. The current
  storage reconciler scans `.staging`, `raw`, `parquet` and `artifacts`, and protects dataset
  raw/Parquet files plus training-job artifacts; it must also scan a future `models` namespace and
  protect `ModelVersion` artifact/manifest keys. Dataset deletion currently includes training
  artifacts but no separately registered model versions.
- There is no `Model` or `ModelVersion` persistence/API/UI yet, no run-comparison endpoint or UI, and
  no model bundle export. Deployments and inference cache are not implemented.

These existing run and artifact records should be extended, not duplicated. The plan below describes
the proposed product semantics and the missing capabilities.

## 3. Proposed product and data contracts

These are the recommended contracts for owner review. Any change to the accepted security or data
contracts must be recorded in an ADR before the affected implementation checkpoint.

### 3.1 Experiment identity and comparison

- One `TrainingJob` represents one immutable experiment run. Its existing UUID is the experiment-run
  identifier used by history, comparison, registration provenance and deletion. The UI may call it
  an **experiment**, but the backend does not create a second `Experiment` table that duplicates the
  job's configuration, result and lifecycle fields.
- This preserves the Phase 4 decision not to introduce a Projects/grouping layer. A future grouping
  concept would require a separate, explicit product decision and migration.
- Comparisons accept between two and four distinct completed (`succeeded`) runs owned by the current
  user. Failed, queued, running and cancelled runs cannot be included in metric comparisons.
- For an apples-to-apples comparison, all selected runs must use the same immutable dataset version,
  task type, target column, train/validation/test percentages, random seed, stratification setting,
  duplicate-removal setting and the same set of pre-split `drop_rows` operations. Estimator choice,
  estimator parameters, selected features and train-fitted transformations may differ; those are
  experimental variables and must be shown in the comparison context.
- Metrics are compared by named partition and metric. The test partition is the primary comparison;
  train and validation metrics remain visible as context and are not silently substituted when a
  test metric is unavailable. Classification and regression use their own metric sets. Missing
  metrics remain absent, not zero. Curves are not averaged or overlaid as if their underlying samples
  were identical.
- Comparison responses disclose enough run metadata to interpret differences: run ID/time, dataset
  version, task/target, algorithm and effective parameters, selected features/preprocessing, split
  settings, matrix format and evaluation metrics. They do not expose storage keys, filesystem paths,
  secrets or raw dataset rows.
- The comparison API is owner-scoped, bounded, private/no-store and rejects incompatible selections
  with a stable error code and a useful remedy. An unknown or foreign run must not reveal whether it
  exists.

### 3.2 Model and immutable model versions

- `Model` is an owner-owned logical registry entry with a display name, optional description and
  timestamps. Names are unique per owner without case sensitivity. A model may temporarily have no
  versions; this is required for the deletion-impact behavior in ADR-0008.
- `ModelVersion` is an immutable, monotonically numbered version within one model. Its identity,
  source run, algorithm/task, effective parameters, evaluation snapshot, dataset/run provenance,
  artifact digest/size, safe manifest metadata and dependency versions are captured at registration.
  A new registration creates a new version; an existing version is never overwritten or edited.
- A successful run may be registered only by its owner and only when its artifact and sidecar
  manifest still exist and pass the existing skops integrity/compatibility checks. A run may be
  registered at most once in the same model. Creating a model from a run creates its first version;
  adding a later successful run creates the next version on an existing model.
- The recommended lifecycle is an independently owned artifact copy for each registered version,
  stored under a version-specific private key such as
  `models/{owner_id}/{model_id}/{version_id}/model.skops` with an adjacent manifest. This decouples
  the registry file from the training-job artifact and makes version deletion unambiguous. The
  additional bytes count against the owner's existing storage quota; registration must fail before
  publication when the quota or free-space reserve would be exceeded.
- Registration must lock the owner before quota accounting and the model row before allocating a
  version number. Copy to a private staging file, verify the copied digest/size, atomically publish
  the final key, and commit the version row. If the database transaction fails, remove the
  unpublished copy; if cleanup fails, leave a recoverable journal/reconciliation path rather than
  silently leaking a file.
- The database must enforce owner consistency between the model, source run and version (composite
  owner-aware foreign keys or an equivalent database constraint), not rely solely on UI checks.
  Unique constraints protect per-model version numbers and duplicate registration of one source run
  within the same model. API reads and writes always include the authenticated owner predicate.
- Model metadata (name/description) may be edited. Model-version metadata and artifact references
  are immutable. The registry never loads artifacts with pickle/joblib or a trust list derived from
  the downloaded file; it reuses the fixed skops trust boundary from ADR-0004.

### 3.3 Downloadable bundle

- A version download is a ZIP assembled on demand; the ZIP itself is not a separately persisted
  artifact. This avoids a second lifecycle and avoids storing multiple copies of the same bundle.
- The bundle contains exactly the required functional files:
    - `model.skops` — the verified fitted preprocessing/estimator pipeline.
    - `manifest.json` — the registry-version manifest, including schema, task/algorithm, provenance,
      artifact size/SHA-256 and dependency versions.
    - `requirements.txt` — exact compatible dependency pins derived from the verified artifact
      manifest, including optional dependencies only when required by that model.
    - `predict.py` — a small executable example that accepts raw feature values and uses the same
      fixed safe-loading policy; it must not use pickle/joblib or trust types from an unverified file.
- The bundle endpoint is owner-scoped, returns `application/zip` with a safe filename and
  `Cache-Control: private, no-store`, verifies the stored bytes before packaging, and uses bounded
  temporary storage rather than loading an unbounded archive into API memory. ZIP member names are
  fixed constants; no user-controlled path is written into the archive.
- Tests inspect the generated ZIP entries, extracted hashes, manifest fields and pinned versions.
  The example script must be executable in a clean environment built from the included requirements
  and must produce a prediction for a small example input.

### 3.4 Deletion, provenance and storage consistency

- Experiment deletion targets one experiment run (`TrainingJob`). Model versions registered from
  that run are dependent resources and are included in the impact. A model whose only version is
  removed remains as an empty registry entry, and the impact explicitly shows that outcome.
- Model deletion includes all of its versions. Model-version deletion affects only that version.
  Dataset deletion includes all runs and model versions derived from every version of that dataset;
  it also lists any model entries left with no versions. The impact names every affected resource
  and summarizes artifact and manifest file counts/bytes by kind.
- Queued/running ingestion or training work remains a blocker where it can still publish a file or
  mutate a dependent record. The user must finish or cancel that work before confirming deletion.
  Phase 7 deployments will add their own active-deployment blockers; Phase 6 must not invent a
  deployment lifecycle.
- Each deletion follows ADR-0008: owner-bound short-lived token over a canonical impact fingerprint,
  owner/resource/job row locks in a documented consistent order, impact recomputation before
  delete, `409` with fresh impact for stale confirmation, blocker rejection, and one database
  transaction that removes rows and journals every existing storage key for idempotent purge.
- Every registered model-version artifact and manifest is a `model_artifact` storage-deletion entry
  with `source_type='model_version'`. Dataset and experiment cascades also journal their
  training-job artifacts/manifests and registered-version artifacts/manifests without duplicate
  storage keys. The reconciler must protect files referenced by either `TrainingJob` or
  `ModelVersion` and remove old unreferenced model files after the existing grace period.
- The owner's quota calculation includes dataset raw/Parquet bytes, training-job artifacts and
  registered-version copies. Quota checks and registration serialize on the owner row, matching the
  existing training-artifact admission pattern. Pending deletion files remain journaled and are
  retried; their rows stop counting toward the quota once the owning resource is deleted, consistent
  with the existing dataset/training deletion policy.
- There is no inference artifact cache in Phase 6. The delete service should expose one
  model-version invalidation seam and call it before file references are removed; Phase 7 supplies
  and tests the real cache eviction implementation when that cache exists.

## 4. Checkpoint sequence

| Checkpoint | Scope                                                       | Exit gate                                                                                                                                                                                        | Final status                                    |
| ---------- | ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------- |
| P6-CP1     | Experiment comparison contract and owner-scoped API         | Positive/negative comparison tests prove eligibility, fairness constraints, metric semantics, privacy and bounded response shape                                                                 | Owner-approved, committed and pushed; CI passed |
| P6-CP2     | Experiment history and comparison UI                        | Browser can select compatible completed runs, compare classification/regression metrics and inspect configuration differences; loading/empty/error states are tested                             | Owner-approved, committed and pushed            |
| P6-CP3     | Model registry persistence, registration and metadata API   | Migration, owner-safe Model/ModelVersion APIs, verified version-specific artifact copy, immutable metadata, quota and concurrent version allocation pass tests                                   | Owner-approved, committed and pushed; CI passed |
| P6-CP4     | Bundle export and model registry UI                         | A registered version can be inspected and downloaded; ZIP contents/hashes/pins/example prediction pass tests; browser registry/version flows pass                                                | Owner-approved, committed and pushed; CI passed |
| P6-CP5     | Confirmed deletion for experiment runs, models and versions | Fresh/stale tokens, blockers, cascades, file journaling, retry purge, quota release, orphan protection and existing dataset deletion regressions pass                                            | Owner-approved, committed and pushed; CI passed |
| P6-CP6     | Full integration and Phase 6 exit                           | Real PostgreSQL/Redis/worker integration and live browser flow prove compare → register → version → download → confirmed deletion; local verification and hosted CI pass; owner approves closure | Owner-approved, committed and pushed; CI passed |

### P6-CP1 — Experiment comparison contract and API

**Scope**

- Add a bounded comparison request/response schema and owner-scoped comparison endpoint for two to
  four training-job IDs. Keep the existing training-job list/detail/cancel contracts intact.
- Implement eligibility and evaluation-compatibility validation in a focused service/helper, not
  duplicated router conditionals. Normalize supported classification and regression metrics from
  the persisted result shape; missing/unsupported metrics remain absent.
- Return the shared evaluation context, run metadata/configuration differences and per-partition
  metrics without returning internal storage keys or dataset rows. Mark all responses private and
  no-store.
- Keep the endpoint read-only. No database migration, model table, registration behavior or new
  frontend workflow is part of CP1.

**Implemented locally (2026-12-28)**

- Added authenticated `POST /training-jobs/compare` for two to four run IDs. One owner-scoped query
  joins the saved run to its dataset version and dataset, and checks both `TrainingJob.owner_id` and
  `Dataset.owner_id`; a missing or foreign ID returns the same `404` response.
- Only `succeeded` runs are eligible. The endpoint requires the same immutable dataset version,
  task, target, split percentages, seed, stratification, duplicate-removal setting and exact set of
  pre-split `drop_rows` columns. It allows estimator, parameter, feature-selection, imputation,
  encoding and matrix-format differences and returns those per-run details for interpretation.
- Added task-specific allowlists for classification and regression metrics. Values must be finite
  numbers; absent metrics remain absent. The test partition is explicitly primary. The endpoint
  excludes curves, confusion-matrix sample context, raw data, filesystem paths and storage keys,
  and responds with `Cache-Control: private, no-store`.
- Added unit coverage for two- and four-run success, duplicate/foreign/incomplete selections,
  evaluation-context mismatches, classification/regression metric filtering, missing test metrics,
  response privacy and OpenAPI request bounds. Added a PostgreSQL/Redis integration scenario using
  one real worker result plus a persisted comparison fixture, including authentication and
  cross-owner checks.
- No migration or dependency changes were required. The generated frontend OpenAPI schema was
  refreshed; no comparison UI or browser changes are part of this checkpoint.

**Observed verification for the local implementation**

- The focused training-router and app/OpenAPI tests passed (`33 passed`); focused Ruff and mypy
  checks passed.
- `scripts/verify.ps1 -SkipE2E` passed after the final ownership check: Python unit suite `521 passed,
25 deselected`; Ruff format/lint; strict mypy (37 source files); frontend Prettier, ESLint,
  TypeScript, generated OpenAPI consistency, `53` Vitest tests, production build, Compose config and
  diff whitespace checks. The Vite main-chunk size advisory remains non-blocking.
- The isolated Compose stack started successfully, Alembic migration completed, and all five
  services (PostgreSQL, Redis, API, ingest worker and training worker) became healthy. The full
  service-backed integration suite passed: `25 passed in 48.55s`, including the new live-training
  plus comparison API scenario, authentication, anonymous rejection and cross-owner rejection.
- The ancillary live Chromium smoke flow initially timed out after 240 seconds at
  `frontend/e2e/auth-live.spec.ts:99` because the expanded fixed sidebar intercepted a main-content
  click. P6-CP2 corrected the content offset and added a browser regression assertion; the ordinary
  browser workspace flow now passes with the expanded sidebar.
- Hosted GitHub Actions push run #96 passed Backend quality, Frontend quality (including the ordinary
  Playwright suite) and Compose integration. The isolated test stack was subsequently removed after
  explicit owner instruction; its containers, disposable volumes, network, image and temporary
  override were verified absent. The normal Compose project was not touched.
- All eight CP1 files were individually committed and pushed to `main`; the final commit is
  `3e2831f` (`docs(progress): record P6-CP1 verification`).

**Acceptance**

- Two-run and four-run valid comparisons return deterministic, finite values for both task types.
- Duplicate IDs, too few/many IDs, foreign/missing IDs, non-successful runs, mixed task/dataset/
  target/split contracts and different pre-split row-selection settings are rejected with stable
  errors. A foreign ID cannot be distinguished from a missing ID by the caller.
- Optional metrics/curves do not cause null dereferences or fabricated zero values. The test
  partition is clearly designated as primary.
- Unit tests cover all contract predicates and metric shapes. API tests cover authentication,
  owner isolation, cache headers, response bounds and OpenAPI schema generation.
- Backend lint, strict mypy and the full Python suite pass. Generated frontend API types are updated
  only if the new public endpoint changes OpenAPI.

### P6-CP2 — Experiment history and comparison UI

**Scope**

- Extend the existing Experiments run list with selection controls for completed runs and a bounded
  comparison action. Do not build a separate project/grouping UI.
- Add a comparison view that shows primary test metrics side by side, optional train/validation
  metrics separately, and the configuration differences needed to interpret the result (algorithm,
  parameters, features/preprocessing and matrix format).
- Make classification and regression comparison layouts task-specific. Do not compare unlike
  metric scales in a shared unlabelled chart. Keep selection bounded and reject or explain
  incompatible runs before navigation.
- Preserve existing run detail, setup reopening, live polling, cancellation and evaluation charts.

**Acceptance**

- Frontend tests cover selection limits, incompatible selection feedback, both task types, missing
  metrics, comparison loading/failure/empty states and accessible keyboard operation.
- Browser tests cover selecting runs from history and opening a comparison with the expected
  metrics/configuration. Existing experiment-to-training/detail flows remain green.
- TypeScript, ESLint, Prettier, full Vitest suite, production build and ordinary Playwright suite pass.

**Implemented locally (2026-12-28)**

- Extended the existing Experiments history with accessible run-selection checkboxes. Only
  successful runs can be selected, selection is bounded to four distinct runs, and keyboard users
  can select/unselect runs. The compare action remains disabled until at least two runs are selected.
- Added a typed React Query client call to `POST /training-jobs/compare`. The API remains the
  authority for compatibility; a rejected selection is explained in the history view rather than
  navigating to a broken comparison.
- Added `/experiments/compare?runs=...` with strict URL selection validation, shared evaluation
  context, primary test-set metric tables, optional train/validation tables, explicit missing-value
  rendering, and per-run algorithm/parameter/feature/preprocessing/matrix-format details. Metric
  ordering is task-specific for classification and regression. Runs without train/validation
  partitions receive an explicit empty-state explanation.
- Fixed the expanded-sidebar overlap by keeping the workspace content offset synchronized with the
  sidebar width. The existing sidebar browser flow now asserts the expanded layout's 256px offset.
- Preserved the existing run-detail links, wizard navigation, job polling, cancellation and
  evaluation-chart behavior. No backend contract, database migration or dependency changed.
- Added component coverage for selection bounds, keyboard selection, incompatible feedback,
  classification/regression metrics, absent metrics, loading, API failure, malformed links and empty
  train/validation partitions. Added a browser comparison flow and an empty-history test. Increased
  the existing multi-step wizard test timeout from five to ten seconds because its full interaction
  sequence intermittently exceeded the default under parallel Vitest worker load.

**Observed verification for the local implementation**

- Full frontend Vitest suite: `60 passed` across 11 files. TypeScript, ESLint, Prettier and generated
  OpenAPI type consistency passed. Production build passed; the existing Vite main-chunk advisory
  remains (main JS 611.49 kB, 178.80 kB gzip; lazy chart chunk 433.79 kB, 121.95 kB gzip).
- Ordinary Playwright suite: `10 passed, 1 skipped` (the skipped test is the intentionally opt-in
  real-service `@live` flow). The new comparison browser test verifies selecting two runs from
  history, posting their IDs and rendering the expected metrics/configuration. The workspace browser
  test verifies the expanded sidebar content offset.
- The repository-wide `scripts/verify.ps1 -SkipE2E` gate passed all backend, frontend, OpenAPI,
  production-build and Compose-configuration checks after the wizard test timeout adjustment.
- CP2 remains local only pending owner review. No CP2 files have been committed or pushed. Existing
  untracked `HANDOFF.md` remains untouched.

### P6-CP3 — Model registry persistence, registration and metadata API

**Scope**

- Add the next Alembic migration after `0006_training_lifecycle` for owner-scoped `models` and
  immutable `model_versions`. Include owner-aware relational constraints, case-insensitive
  per-owner model-name uniqueness, unique per-model version numbers, source-run uniqueness within a
  model, indexes for owner listing and version history, and explicit cascade behavior.
- Add typed schemas/services and authenticated owner-scoped APIs to create a model from a successful
  training run, append a version to an existing model, list models, inspect model/version metadata,
  and rename/update model description. Do not add bundle download yet.
- Verify source artifacts with the current skops loader and manifest validation before registration.
  Publish an independent artifact/manifest copy using private staging and atomic rename. On database
  failure, clean up the unpublished copy safely.
- Serialize storage-quota accounting on the owner row and version-number allocation on the model
  row. Enforce immutability of version metadata and ownership in the database/service boundary.
- Update storage accounting and artifact reconciliation to include registered model-version copies.

**Acceptance**

- A successful owner's run can create a model and version; a later run can append the next version.
  Failed/running/queued/cancelled runs, foreign runs, missing/tampered files, invalid manifests and
  quota/free-space exhaustion are rejected without leaving database rows or unreferenced published
  files.
- Concurrent registrations cannot allocate the same version number. Re-registering the same run
  into the same model is rejected deterministically.
- Cross-owner access returns not found; database constraints prevent mismatched owner IDs. Version
  metadata cannot be edited through the API.
- Real PostgreSQL tests cover constraints, migration ancestry, owner isolation, transaction
  rollback, concurrent allocation and quota locking. Unit tests cover staging, digest and cleanup.
- Full backend unit, lint, format and mypy checks pass; Alembic upgrade/downgrade SQL generation is
  checked without touching the normal development database.

**Implemented and verified (2026-12-29)**

- Added migration `0007_model_registry` with owner-scoped `models` and immutable `model_versions`,
  case-insensitive per-owner names, per-model version/source-run uniqueness, owner-aware composite
  foreign keys, indexes, and a PostgreSQL trigger that rejects version metadata updates.
- Added typed registration, append-version, list, detail, history and model-metadata update APIs.
  All endpoints are authenticated and owner-scoped; responses keep storage keys and filesystem paths
  private. Bundle download remains deferred to CP4.
- Registration verifies the source skops artifact and manifest, snapshots the successful run's
  provenance/configuration/evaluation, copies the artifact and manifest through private staging, and
  publishes the independent copy only after integrity checks. Failed persistence safely cleans up or
  journals unpublished files, including ambiguous commit outcomes.
- Added owner-row-serialized storage quota accounting across datasets, ingestion, training and
  registered copies. Version allocation is serialized on the model row. Artifact reconciliation now
  protects registered model-version files and scans the model storage namespace.
- Added unit coverage for registry models, router contracts, service behavior, staging/integrity/
  cleanup and shared storage accounting, plus a real PostgreSQL integration scenario for owner
  isolation, source-run eligibility, immutable versions, duplicate registration, concurrent version
  allocation and quota accounting.
- Improved the isolated stack-smoke harness so its integration runner shares the API's Linux named
  storage volume and receives the same resolved PostgreSQL credentials. Added the missing standard
  `httpx` development dependency to the locked test environment. The live browser flow now verifies
  terminal training-run list refresh and asserts persisted dataset/version IDs and string-valued form
  controls.

**Observed verification**

- Full Python suite: `539 passed, 26 deselected`. Ruff passed; strict mypy reported no issues in 46
  source files. `git diff --check` passed.
- Frontend TypeScript, ESLint, Prettier, Vitest (`60 passed` across 11 files) and production build
  passed. The production build retains the existing non-blocking Vite chunk-size advisory.
- Real PostgreSQL/Redis/worker integration suite: `26 passed`, including the CP3 model-registry
  registration, owner-isolation, immutability, concurrency and quota scenario. Alembic migrated to
  `0007_model_registry`; offline upgrade SQL generation completed through the new revision.
- Live Chromium flow: `1 passed` against the same isolated API, PostgreSQL, Redis and workers. It
  exercises account creation/login, ingestion, experiment preparation, training, artifact
  verification, reopening persisted experiment setup, dataset deletion and account security.
- The exact disposable Compose project's containers, volumes, network, images and temporary override
  were removed and verified absent. The normal development Compose project was not touched.
- The final CP3 follow-up passed hosted GitHub Actions run #111 across Backend quality, Frontend
  quality and Compose integration.

### P6-CP4 — Bundle export and model registry UI

**Scope**

- Add the owner-scoped version-bundle endpoint using bounded temporary storage. Recheck the
  artifact digest and manifest immediately before packaging; pin dependencies from the verified
  manifest and include the fixed safe-load policy in the example script.
- Add the Models registry navigation/page, model detail/version history, registration from a
  successful experiment run, append-version flow and bundle download action.
- Display immutable version facts: version number, creation time, source run, algorithm/task,
  evaluation summary, artifact size and compatibility/dependency metadata. Clearly distinguish
  mutable model description/name from immutable version details.
- Keep filesystem paths and storage keys private. Use safe download filenames and no-store headers.

**Acceptance**

- Archive tests assert the exact required members, fixed member paths, artifact and manifest hashes,
  requirements pins and absence of unrelated files/secrets. The example prediction script executes
  against a clean environment and a small example input.
- Tampered artifacts/manifests and unavailable optional dependencies fail safely; no unsafe
  serializer fallback is permitted.
- API tests cover authentication, owner isolation, cache/content-disposition headers, archive size
  bounds and corrupted-file behavior. Browser tests cover model creation, version history, appending
  a version and downloading the bundle.
- Full frontend/backend static and unit checks, production build and ordinary Playwright suite pass.

**Implemented and verified locally (2026-12-29)**

- Added the owner-scoped model-version bundle endpoint. It checks ownership for both model and
  version, verifies the saved artifact and manifest again at download time, and responds with a safe
  ZIP attachment using private/no-store and `nosniff` headers. Temporary exports are written under a
  private download directory and removed after the response is streamed.
- The archive contains exactly `model.skops`, `manifest.json`, `requirements.txt` and `predict.py`.
  Dependency pins come from the verified model manifest, with pandas pinned to the current locked
  runtime because the existing artifact manifest does not record pandas. The example verifies the
  artifact digest and fixed skops trust policy, validates the saved pipeline and estimator, and
  predicts from original raw feature columns; it does not use pickle/joblib.
- Replaced the Models placeholder with registry list/detail/version-history pages. Users can register
  a successful run, append a later successful run as another immutable version, edit model name and
  description, inspect evaluation/compatibility metadata, and download a version bundle. Successful
  artifact-bearing runs also expose a direct **Register model** link from Experiments history.
- Regenerated the OpenAPI client schema for the binary endpoint. No migration or dependency/lockfile
  change was required. Existing untracked `HANDOFF.md` was left untouched.

**Observed verification**

- Bundle unit tests: `3 passed`. The positive case checks exact members, hashes and dependency pins,
  creates a fresh virtual environment, installs the exported requirements and executes `predict.py`
  successfully. Tampered artifact and inconsistent manifest cases are rejected.
- Full Python suite: `542 passed, 26 deselected`. Ruff format/lint and strict mypy passed.
- Frontend Vitest: `62 passed`; TypeScript, ESLint, Prettier and generated OpenAPI consistency passed.
  Production build passed with the existing non-blocking Vite large-main-chunk advisory. Ordinary
  Playwright passed `11` tests with the opt-in `@live` test intentionally skipped.
- `scripts/verify.ps1 -SkipE2E` passed the full repository verification.
- Real PostgreSQL/Redis/worker integration: `26 passed in 62.83s`, including bundle content/header/
  digest checks, response cleanup and foreign-owner rejection. Live Chromium against the same
  isolated services: `1 passed in 29.2s`.
- The exact disposable Compose project `mccarthy-stack-smoke-20261229-071733-281aaf09`, its
  containers, volumes, network, images and temporary override were removed. The normal development
  stack was not touched.
- The final CP4 follow-up passed hosted GitHub Actions run #114 across Backend quality, Frontend
  quality and Compose integration. Vite continues to report its non-blocking main JavaScript
  chunk-size advisory (638.38 kB); the evaluation-chart bundle remains separately lazy-loaded.

### P6-CP5 — Confirmed deletion and storage lifecycle

**Implementation status:** complete, owner-approved, committed and pushed on 2026-12-30. Hosted
GitHub Actions run #115 passed Backend quality, Frontend quality and Compose integration.

**Scope**

- Add impact and confirmed-delete APIs for experiment runs, models and model versions. Reuse the
  signed impact-token pattern and response conventions from the dataset deletion flow.
- Include all dependent model versions and empty model records in the impact. Include artifact and
  manifest file counts and bytes. Include queued/running training blockers where appropriate.
- Extend dataset deletion impact and confirmation so dataset cascades include registered model
  versions and model entries left empty. Maintain one canonical file-key set so a shared impact
  cannot queue the same storage key twice.
- Write storage-deletion journal entries in the same transaction as row deletion. Extend the worker,
  orphan reconciler, quota calculations and tests for `ModelVersion` artifact/manifest keys.
- Add the model-version invalidation seam required by ADR-0008; the actual inference cache remains
  Phase 7 work.
- Add user-facing confirmation dialogs that show every affected run, model, version, blocker and
  file/byte total. A stale token must refresh the displayed impact; it must never silently delete
  resources that were not shown to the user.

**Acceptance**

- Owner isolation, expired/foreign/stale tokens, changed impact, blocker behavior, duplicate file
  keys, model-with-zero-versions behavior and concurrent registration/deletion are tested.
- A confirmed delete removes rows and enqueues all file keys atomically. Purge retries are
  idempotent; failed deletion remains visible in the journal; reconciliation protects referenced
  model files and removes only old unreferenced files.
- Dataset deletion still removes raw, Parquet, training artifact and registered-version files, and
  reports all affected records. Deleting a run removes versions sourced from it; deleting one
  version preserves its model and other versions; deleting a model removes all its versions.
- Quota accounting immediately reflects deleted database references and remains serialized against
  concurrent training/registration. The deletion invalidation seam is called before references are
  removed.
- Unit, real PostgreSQL/Redis worker integration, frontend and regression tests pass.

**Implemented locally (2026-12-30)**

- Added authenticated, owner-scoped impact and confirmed-delete APIs for experiment runs
  (`/experiments/{job_id}`), models (`/models/{model_id}`) and individual model versions
  (`/models/{model_id}/versions/{version_id}`). Their signed impact tokens use a separate
  HMAC-derived key context bound to owner, resource type/id, full impact fingerprint and expiry.
  Stale or expired tokens return `409` with a new impact; the caller must review and confirm again.
- Experiment impact includes the source dataset, the selected run, all registered versions derived
  from that run, affected models and exact artifact/manifest file totals. Queued/running runs block
  deletion. Confirmation journals the training artifact and registered-version copies, deletes
  version rows first to satisfy the existing source-run `RESTRICT` foreign key, then deletes the run.
  Parent model records remain, including when the last version is removed.
- Model impact lists all versions, source runs and files. Model deletion removes the logical model
  and all its versions while retaining source runs. Individual version deletion removes only that
  version and its artifact/manifest, retaining the model and source run.
- Dataset impact now lists derived experiments, registered model versions and logical models that
  may become empty. Dataset confirmation journals raw uploads, Parquet snapshots, training
  artifacts/manifests and registered-version artifacts/manifests. Version rows are deleted before
  the dataset cascade so the source-run `RESTRICT` constraint remains enforced.
- Added shared canonical storage-file collection, duplicate-key validation, impact totals and
  transactional journal upsert. The existing purge worker, reconciliation and owner storage
  accounting already understand registered model versions from CP3; CP5 connects them to the new
  deletion cascades. Added the ADR-0008 model-version cache invalidation seam; actual inference cache
  eviction remains Phase 7 work.
- Added a shared confirmation dialog and deletion actions to Experiments, Models and model-version
  details. The dataset dialog now shows dependent experiments, registered versions and models left
  empty. Stale impact replaces the preview and resets the user's confirmation. Dataset deletion
  also invalidates experiment/model list caches.
- Regenerated the typed OpenAPI client. No database migration, dependency or lockfile changes were
  required.
- Added a temporary root-level CP6 continuation guide with the accepted scope and test checklist;
  that handoff was retired and removed after Phase 6 closure.

**Observed verification**

- Full `scripts/verify.ps1 -SkipE2E` passed: Python unit suite `550 passed, 26 deselected`; Ruff
  format/lint; strict mypy (48 source files); frontend Prettier, ESLint, TypeScript, generated
  OpenAPI consistency, Vitest (`64 passed` across 12 files), production build, Compose configuration
  and `git diff --check`.
- Focused deletion UI tests: `15 passed` across Experiments, Models and Datasets, including signed
  confirmation and presentation of dependent registered resources.
- Real PostgreSQL/Redis/worker integration: `26 passed in 46.11s`. The extended registry flow
  covers stale confirmation, owner isolation, active-run blockers, version-only deletion, run/version
  cascades, full model deletion, dataset cascades, empty parent-model retention, concurrent
  registration-versus-deletion, reconciler protection for referenced model files and worker-backed
  artifact purge.
- Live Chromium against the same isolated services: `1 passed in 36.1s`. Migration to
  `0007_model_registry` and API readiness succeeded.
- Disposable Compose project `mccarthy-stack-smoke-20261230-020558-4cb60b1d`, its containers,
  volumes, network and temporary override were removed and verified absent. The normal development
  Compose project was not running and was not touched.
- Production build retains the non-blocking Vite main-chunk advisory (main JavaScript 654.89 kB;
  lazy evaluation-chart chunk 433.79 kB). CP5 hosted GitHub Actions run #115 passed all three
  required jobs for the approved push.

### P6-CP6 — Integration and Phase 6 exit

**Scope**

- Exercise the complete Phase 6 path against an isolated disposable Compose project: create/login,
  upload/process a dataset, prepare and train at least two compatible runs, compare them, register
  versions, download and inspect a bundle, then exercise confirmed deletion at version/model/run/
  dataset levels.
- Include negative and concurrency cases: owner isolation, incompatible comparisons, failed-run
  registration, tampered manifest/artifact, quota exhaustion, version allocation races, stale delete
  token, active training blocker, worker purge retry and orphan preservation.
- Run the standard repository verification and the service-backed browser test. Use a uniquely named
  disposable stack and clean up only resources belonging to that exact project after verifying its
  identity; never stop or remove the normal development stack or its data.
- Reconcile this plan, roadmap, architecture docs and `PROGRESS.md` with the actual observed results.

**Acceptance**

- Full Python suite, Ruff format/lint, strict mypy, frontend Prettier/ESLint/TypeScript/OpenAPI
  consistency/Vitest/build, ordinary Playwright suite, real PostgreSQL/Redis/worker integration and
  live Chromium flow pass.
- Migration upgrades from the previous head on a disposable database; schema constraints and
  downgrade behavior are checked without deleting owner data.
- The full comparison → registration → version → bundle → confirmed deletion workflow passes with
  real files and real worker-backed purge. All owner-boundary and negative cases pass.
- Hosted GitHub Actions completes all required jobs successfully for the final candidate. Hosted CI
  is reported only after its actual result is observed.
- The owner reviews the implementation and evidence and explicitly approves Phase 6 closure. **Passed:**
  owner approval was given on 2026-12-30 after local verification, real-service/browser integration,
  migration round-trip, isolated-stack cleanup and hosted GitHub Actions run #116 all passed.

## 5. Phase 6 exit criteria

Phase 6 is complete only when:

- Users can compare two to four completed compatible runs with the same evaluation context and
  task-appropriate metrics, without mixing classification/regression or fabricating missing values.
- Experiment history remains durable and owner-scoped, with no duplicate grouping entity.
- Successful runs can be registered as models with immutable, independently stored versions and
  verified provenance/manifest metadata.
- Users can download a portable ZIP containing the artifact, manifest, exact requirements and a
  working safe example prediction script.
- Experiment, model and model-version deletion requires a current owner-visible impact and signed
  confirmation; blockers prevent unsafe cascades.
- Dataset, run, model and version cascades journal every artifact/manifest key; worker retries and
  reconciliation eventually remove the files without deleting referenced storage.
- Quota, ownership, concurrency, immutability, artifact integrity and cleanup invariants are covered
  by unit and real-service tests.
- Full browser integration, local verification, hosted CI and owner review pass. CI green or a
  locally passing unit suite alone is not production readiness.

## 6. Change control and approval

The plan is constrained by the accepted ADRs and MVP scope. Do not add deployments/inference,
hyperparameter search, cross-validation, new ML frameworks, sharing, S3 or other unapproved scope.
Any change to artifact trust, owner isolation, resource limits, deletion semantics or the data model
must receive an explicit decision and an updated ADR before implementation.

**Owner-approved Phase 6 plan decisions (2026-12-28):**

1. Confirm that one `TrainingJob` is one experiment run and that no parent experiment/project
   grouping table is needed for this MVP.
2. Confirm that registering a run makes an independent version-specific artifact/manifest copy and
   charges those bytes to the existing owner storage quota.
3. Confirm the strict comparison eligibility contract (same dataset version, task, target, split,
   seed and pre-split row-selection operations), while allowing model/features/preprocessing
   differences to be compared and displayed.
4. Confirm that deleting an experiment run cascades its registered model versions, while the model
   entry remains visible with zero versions; model and dataset deletions follow the cascades above.

The plan is approved. P6-CP1 through P6-CP4 are owner-approved, committed and pushed; hosted CI run
#114 passed all three jobs for the final CP4 follow-up. P6-CP5 is owner-approved and pushed as
`2b0dcaae80c92753bc5c3c0783193e321aabf8e2`; hosted GitHub Actions run #115 passed all three
required jobs. P6-CP6 is owner-approved, committed and pushed as
`2d618e46b3f2480b55240b81846f4f196c231110` (`test(phase6): complete registry integration exit
checks`). Its repository gate passed (`550` Python tests, `26` deselected, `64` frontend tests, Ruff,
mypy, TypeScript, ESLint, Prettier, OpenAPI consistency and production build). Ordinary Playwright
passed `11` tests with one opt-in live test skipped; the separate live Chromium flow passed. The full
isolated stack-smoke wrapper passed image build, Compose startup, Alembic migration, migration
downgrade/upgrade round-trip, real PostgreSQL/Redis/worker integration (`26 passed`) and live
Chromium (`1 passed`). Its exact disposable resources were removed and verified absent. Hosted
GitHub Actions run #116 passed Backend quality, Frontend quality and Compose integration for the
CP6 commit. The owner reviewed and approved Phase 6 closure on 2026-12-30. **Phase 6 is complete.**
Phase 7 is the next planned phase and is not authorized or started by this closure. Any change to the
accepted Phase 6 decisions requires review before implementation.
