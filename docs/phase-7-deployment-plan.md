# Phase 7 — Deployments and inference API

**Status:** **Complete and owner-approved (2026-12-31).** P7-CP1 through P7-CP6 are committed,
pushed and CI-verified. Final commit `006f6485f3301817ca0c5b4d9a6642a3e803b19a`; GitHub Actions
run #216 passed Backend quality, Frontend quality and Compose integration.

**Release mapping:** Phase 7 has no separate version or release tag. It is a completed development
phase. The next planned release is the Phase 8 self-hosted beta, `v0.9.0-beta`; Phase 9 targets the
stable `v1.0.0` release.

## Goal

Turn an immutable registered model version into a managed, API-accessible deployment. The MVP
serves one-record predictions in the FastAPI process, protected by deployment-scoped API keys,
bounded concurrency, a bounded verified-artifact cache, request limits and separate queue/load/
prediction deadlines.

## Accepted constraints

- Follow [ADR-0002](adr/0002-inference-hosting-and-api-keys.md). The API process is the inference
  process for the MVP; a separate inference service and hard cancellation are deferred.
- Reuse the existing `INFERENCE_*`, `API_KEY_PEPPER`, `API_KEY_ROTATION_GRACE_HOURS` and
  `API_KEYS_MAX_PER_DEPLOYMENT` settings and validation. They are existing configuration
  groundwork, not a new Phase 7 feature.
- A deployment binds to one immutable `ModelVersion`, never to a mutable model alias or source
  training job. The same version may have more than one separately named deployment; each
  deployment has its own lifecycle and API keys. The MVP does not add environment/stage concepts.
- New deployments start inactive. Activation is not allowed until the verified load, cache-budget
  check and schema-derived self-check are implemented. A deployment must not be shown as active
  merely because its database record exists.
- Public prediction requests are one raw-feature JSON object. Batch prediction is outside the MVP.
- API-key plaintext is returned only from create/rotate, with `Cache-Control: no-store`; only a
  pepper-keyed HMAC-SHA-256 digest and a non-secret lookup prefix are persisted.
- Model-version deletion must cascade through dependent deployments and their keys. The Phase 7
  integration checkpoint must extend the existing confirmed-deletion impact and purge invariants
  rather than bypassing them.
- No PyTorch/Hugging Face, hyperparameter search, cross-validation, sharing, S3, separate inference
  service or multi-process inference cache is added in this phase.

## Checkpoint sequence

| Checkpoint | Scope                                                  | Exit gate                                                                                                                                                        | State                     |
| ---------- | ------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------- |
| P7-CP1     | Deployment persistence and owner-scoped management API | Real PostgreSQL migration; owner-isolated create/list/detail; immutable version binding; inactive-by-default state; disclosed deletion cascades                  | Owner-approved 2026-12-30 |
| P7-CP2     | Deployment API-key lifecycle                           | Show-once generation, HMAC storage, list/revoke/rotate, grace-period capacity and pepper-rotation tests                                                          | Owner-approved 2026-12-31 |
| P7-CP3     | Inference runtime and resource guards                  | Verified skops loader, single-flight bounded LRU cache, concurrency gate, body/string limits and distinct deadlines                                              | Owner-approved; CI green  |
| P7-CP4     | Activation and public prediction API                   | Activation preflight and synthetic self-check; deployment-key authentication; strict one-record validation; stable prediction/error responses and cache eviction | Owner-approved; CI green  |
| P7-CP5     | Deployment frontend                                    | Create and inspect deployments, activate/deactivate, show-once key handling, revoke/rotate and usable prediction endpoint guidance                               | Owner-approved 2026-12-31 |
| P7-CP6     | Integration and Phase 7 exit                           | Real-service lifecycle and inference tests, deletion cascades, live browser path, migration round-trip, hosted CI and owner approval                             | Owner-approved; CI green  |

## P7-CP1 — Deployment persistence and management API

### Scope

- Add a `deployments` table with UUID identity, owner, exact model-version reference, display name,
  lifecycle status and timestamps.
- Enforce the model-version/owner relationship with a composite foreign key so an owner cannot
  bind a deployment to another owner's model version.
- Create deployments in `inactive` state. `active` is reserved for the later activation
  checkpoint; creation alone cannot enable prediction.
- Add owner-scoped `POST /deployments`, `GET /deployments` and `GET /deployments/{id}` endpoints.
- Return only public deployment and registered-version metadata. Never return artifact storage
  keys, filesystem paths, hashes that are not needed by the client, or private manifest content.
- Use bounded pagination, stable ordering, `Cache-Control: private, no-store`, standard error
  envelopes and generated OpenAPI types.
- Make dependent deployment rows cascade with their immutable model version. API keys are added in
  CP2 and must follow the same owner/deployment cascade.
- Extend the signed deletion-impact previews for model-version, model, experiment and dataset
  deletion to list every affected deployment (safe identity, model/version, status and deletion
  outcome). The deployment list is part of the impact fingerprint; a changed deployment set makes
  an old confirmation token stale. Update both the shared model/experiment deletion dialog and the
  dataset-specific confirmation review so the cascade is visible before confirmation.

### Verification

- Unit/API tests cover valid creation, unknown version, cross-owner version, invalid names,
  duplicate names for one owner, pagination, detail lookup and cross-owner `404` behavior.
- A real PostgreSQL integration test applies the new Alembic revision and verifies the composite
  owner constraint, model-version cascade and database checks.
- Real-service deletion integration proves deployments are disclosed in each applicable impact and
  are removed only through the corresponding confirmed model-version/model/experiment/dataset
  cascade.
- Existing registry, deletion and authentication tests remain green.
- Full repository verification, OpenAPI drift check and `git diff --check` pass.

### P7-CP1 implementation evidence (2026-12-30)

- Added revision `0008_deployments`, the owner-composite model-version foreign key, per-owner
  case-insensitive deployment-name uniqueness, and inactive-by-default deployment records.
- Added owner-scoped `POST /deployments`, `GET /deployments`, and `GET /deployments/{id}`.
- Extended all four confirmed-deletion previews and the frontend confirmation UI to disclose
  deployments tied to the model versions being removed.
- Verification: backend unit suite 429 passed; disposable PostgreSQL migration downgrade/upgrade
  round-trip passed; 26 real-service integration tests passed; live Chromium lifecycle test 1/1
  passed; frontend suite 67 passed; production-code mypy checked 55 files with no issues; Ruff,
  TypeScript, ESLint, Prettier, OpenAPI drift and production build passed.
- The disposable Compose project was explicitly removed and its containers, network and volumes
  verified absent. The owner approved CP1 on 2026-12-30. The final workspace Playwright correction
  was pushed as `4b8ff01`; GitHub Actions run #152 passed Backend quality, Frontend quality and
  Compose integration.

### Not included

CP1 does not activate or serve a deployment, create API keys, load/cache an artifact, change
training behavior or add the Deployments UI. Those are later checkpoints.

## P7-CP2 — Deployment API-key lifecycle

- Create `deployment_api_keys` records scoped to one deployment, storing a public prefix, HMAC
  digest, label, creation/expiry/revocation timestamps and rotation ancestry; never persist the
  plaintext secret.
- Generate 256 bits of cryptographically secure key material in the `mk_<prefix>_<secret>` format.
- Return plaintext only once on create/rotate and mark the response `Cache-Control: no-store`.
- List safe metadata, revoke immediately, and rotate with the configured grace period.
- Count active keys and keys still inside their grace period toward the per-deployment limit.
  Grace-zero rotation replaces the old key without requiring a free slot.
- Authenticate a presented key by non-secret prefix lookup, HMAC using `API_KEY_PEPPER`, and
  constant-time digest comparison. Revocation takes effect on the next request.
- Tests prove HMAC separation from `SECRET_KEY`, pepper rotation invalidation, no secret logging,
  show-once behavior, immediate revocation, rotation grace and `api_key_limit_reached` (`409`).

### P7-CP2 implementation evidence (2026-12-31)

- Added `deployment_api_keys` with deployment/owner-bound references, a unique 64-bit public prefix,
  a fixed 32-byte digest, label, expiry/revocation timestamps and one-successor rotation ancestry.
- Added `deployment_api_key_events` for secret-free `created`, `revoked` and `rotated` lifecycle
  records. Both key and event rows cascade with their deployment.
- Added the `mk_<prefix>_<secret>` generator with a 256-bit secret, HMAC-SHA-256 keyed exclusively by
  `API_KEY_PEPPER`, strict token parsing, prefix lookup and constant-time digest comparison.
- Added owner-scoped create/list/revoke/rotate endpoints. Create and rotate are show-once and
  `no-store`; list responses expose only metadata. Deployment-row locking serializes key-limit and
  rotation changes. Grace rotation retains the predecessor until expiry; zero-grace rotation revokes
  it in the same transaction without needing a free key slot.
- Added migration `0009_deployment_api_keys`, model/crypto/OpenAPI tests, migration round-trip checks,
  and real-service integration coverage for limits, owner isolation, revocation, both rotation modes
  and deletion cascades.
- Verification: 444 backend unit tests passed; production-code mypy checked 58 files with no issues;
  Ruff and backend formatting passed. Frontend OpenAPI types match FastAPI; TypeScript, ESLint,
  Prettier, 67 frontend tests and the production build passed. Against isolated PostgreSQL/Redis,
  migration `0009` applied and the downgrade to `0006` / upgrade to `0009` round-trip passed,
  preserving existing owner data. The real-service integration suite passed 26/26, including the
  key lifecycle and deletion cascades; live Chromium passed 1/1. `git diff --check` passed.
- The disposable Compose project `mccarthy-stack-smoke-20261231-000204-0acbd1c6` was removed. Its
  containers, network and volumes were verified absent; both uniquely tagged images and its
  temporary override file were removed. The regular development Compose project was not touched.
- The owner approved CP2 on 2026-12-31. Its 18 changed files were each committed and pushed
  separately; final commit `5008f76`. GitHub Actions run #170 passed Backend quality, Frontend
  quality and Compose integration.

## P7-CP3 — Inference runtime and resource guards

- Added optional database-bound checks to `load_model_artifact`: the artifact SHA-256, artifact size
  and immutable manifest metadata snapshot can now be compared with values stored on `ModelVersion`.
  The runtime does not trust a manifest merely because it agrees with the artifact beside it.
- Added an inference-only runtime that safely resolves registered storage paths, verifies the DB
  snapshot and fixed `skops` trust boundary, derives ordered raw feature names/types from the fitted
  preprocessor, and estimates cache memory using the configured artifact-size factor.
- Added an LRU cache bounded by both entry count and estimated bytes, with single-flight loads and
  epoch-based invalidation so an old in-flight load cannot repopulate a cache after deletion or key
  revocation.
- Added global and per-deployment bounded admission gates. Queue saturation exposes a stable 503
  error and `Retry-After`; load and prediction deadlines return distinct 504 codes. An admission lease
  remains held after either timeout until the underlying non-cancellable worker thread actually ends.
- Added pre-JSON raw-body counting for `POST /v1/deployments/{id}/predict` and iterative string/key
  length validation. The public prediction route remains P7-CP4; CP3 supplies the guard for that
  route without activating deployments early.
- Connected cache invalidation to immediate key revocation, zero-grace rotation, and the existing
  confirmed model-version/model/experiment/dataset deletion paths. Runtime startup and teardown are
  attached to the API lifespan. Inference runtime imports do not enter training execution paths.
- Verification: the complete backend + ML-engine unit suites passed **603 tests**; the focused
  middleware/runtime/loader and app-boundary suite passed **44 tests**. Ruff, Python formatting,
  production-code mypy (65 source files) and `git diff --check` passed. Generated OpenAPI types still
  match FastAPI, and project documentation passes Prettier.
- Against the isolated PostgreSQL/Redis/API/worker stack, Alembic applied cleanly; downgrade to
  `0006` and upgrade back to `0009` preserved existing owner data. The real-service integration suite
  passed **26/26**, and live Chromium passed **1/1**. This run verifies the API lifespan with the new
  inference runtime, plus existing key-revocation and confirmed-deletion flows. The disposable
  Compose project `mccarthy-stack-smoke-20261231-004659-83d1dd4d` was removed; its containers,
  network, volumes, images and override file were verified absent. The regular development Compose
  project was not touched.
- The owner approved P7-CP3 on 2026-12-31. Its 17 changed files were each committed and pushed
  separately; final commit `556c6e7`. GitHub Actions run #187 passed Backend quality, Frontend
  quality and Compose integration.

### CP3 acceptance contract

- Add an inference-only runtime boundary; it may import safe artifact and prediction primitives but
  must not import training workers or training execution code.
- Verify artifact digest, manifest metadata, dependency versions, fixed skops trust types and
  supported pipeline structure before loading. Derive required raw feature names from the fitted
  preprocessor, not from client input or mutable model metadata.
- Implement a bounded LRU cache keyed by model-version identity and artifact SHA-256, bounded by
  both entry count and estimated memory. Loads are single-flight; deactivation, deletion and key
  lifecycle changes invalidate relevant entries as required by ADR-0002.
- Implement global and per-deployment concurrency limits. Queue saturation returns `503` with
  `Retry-After`; a timed-out Python thread retains its slot until it actually finishes.
- Enforce request-body bytes before JSON parsing and maximum string length after parsing.
- Keep queue wait, cold artifact-load and prediction deadlines separate, preserving the distinct
  `artifact_load_timeout` and `prediction_timeout` error codes.

## P7-CP4 — Activation and public prediction API

### Implementation evidence (2026-12-31)

- Added owner-scoped activation and deactivation routes. Activation obtains the deployment lifecycle
  lock, loads the immutable artifact through the CP3 verified runtime, and executes a synthetic
  schema-derived row without reading a dataset row. The deployment becomes active only after the
  self-check succeeds; permanent preflight failures mark it failed, while transient runtime failures
  leave it inactive. Activation is idempotent. Deactivation commits the inactive state before cache
  eviction.
- Added `POST /v1/deployments/{id}/predict`. The route accepts a single JSON record and requires a
  Bearer key belonging to that exact deployment. It deliberately bypasses browser-session/CSRF
  checks only for this exact versioned POST route; every other route remains under the existing
  browser security dependency. The key is checked before admission and rechecked while holding a
  shared deployment lifecycle lock, closing the revoke/deactivate race before model loading.
- The raw input schema is derived from the verified fitted preprocessor, not the manifest's
  transformed output feature list. Validation requires the exact raw feature set, rejects nested
  values and incompatible scalar types, rejects non-finite numeric values, enforces configured
  string and body limits, and builds a single ordered prediction row. The lifecycle lock is released
  before CPU prediction; already admitted work may finish, but later work sees deactivation or key
  revocation.
- Prediction and supported classification-score calculation execute in the same bounded worker
  future and prediction deadline. Only finite JSON scalar predictions and finite, supported
  `predict_proba` / `decision_function` scores are returned; unsupported scores are omitted.
- Added OpenAPI route/authorization assertions, runtime and input-validation unit tests, plus
  real-service coverage for cookie-only rejection, invalid/wrong/revoked keys, inactive deployment,
  activation and repeated activation, successful prediction and probabilities, missing/unknown
  features, bad types, overlong strings, oversized request bodies, deactivation and reactivation.
- Verification: full backend + ML-engine unit suite **617 passed**; focused inference/runtime/app/
  deployment tranche **49 passed**; Ruff, Python formatting and mypy (**56 source files**) passed.
  Frontend OpenAPI generation/check, Prettier, ESLint, TypeScript, Vitest (**67 tests**) and production
  build passed. The existing non-blocking Vite large-chunk advisory remains.
- Against disposable PostgreSQL/Redis/API/worker services, migration downgrade to `0006` and upgrade
  to `0009` preserved owner data; API readiness passed; the real-service integration suite passed
  **26/26**, including the new activation and prediction cases; live Chromium passed **1/1**. The smoke
  script could not receive its interactive cleanup confirmation, so the exact disposable project
  `mccarthy-stack-smoke-20261231-011919-0d261f51` was manually removed. Zero project containers,
  volumes and networks remained; both uniquely named images and the temporary override were removed.
  The regular development Compose project was untouched.
- The owner approved P7-CP4 on 2026-12-31. Its 13 changed files were each committed and pushed
  separately; final commit `f7a7483`. GitHub Actions run #200 passed Backend quality, Frontend
  quality and Compose integration.

## P7-CP5 — Deployment frontend

### Implementation evidence (2026-12-31)

- Replaced the Deployments placeholder with a list and detail route. The list shows owner-scoped
  deployment names, immutable model/version bindings, lifecycle status and timestamps, with empty,
  loading, error and refresh states. The app sidebar displays the deployment total and gives nested
  deployment pages their own page title context.
- Added deployment creation from registered models and their immutable versions. The creation flow
  loads owner-scoped model/version data, requires a display name, and sends only the selected
  `model_version_id` plus the name; deployments still start inactive on the server.
- Added activate/deactivate controls and safe preflight error messages. Lifecycle changes invalidate
  the deployment detail and list queries; create invalidates the list before navigating to the new
  detail page.
- Added API-key creation and rotation with a one-time secret reveal and copy action. The plaintext
  stays in local component state only and is never put in a query cache, URL or persistent browser
  storage. The user must dismiss the reveal; after dismissal the page cannot recover the secret.
  Key creation/rotation/revocation actions are disabled while a secret is being shown. Key lists
  expose only labels, prefixes, status, creation/expiry times and available lifecycle actions.
- Added the versioned prediction URL, the original raw-feature schema and copyable JSON/cURL
  examples. Feature names come from the selected immutable version's persisted experiment
  configuration; primitive input types are mapped from the corresponding source dataset profile,
  not from transformed one-hot output columns. The cURL example uses a placeholder key and shell-safe
  single-quote handling; no secret is embedded in the page's examples.
- Added component tests for inactive deployment creation, activation/deactivation, one-time secret
  display/copy/dismissal, rotation/revocation, prediction guidance and sidebar resource counts.
- Verification: generated OpenAPI types match FastAPI; Prettier, ESLint and TypeScript passed. Vitest
  passed **69 tests across 14 files**. The production build passed with the existing non-blocking Vite
  large-chunk advisory. Playwright passed **11 tests**; the single `@live` service-dependent test was
  skipped by design because this frontend verification was run outside the disposable real-service
  stack.
- The owner approved P7-CP5 on 2026-12-31. Its 11 files were each committed and pushed separately;
  final commit `f1d663c`. GitHub Actions run #211 passed Backend quality, Frontend quality and
  Compose integration.

### Acceptance contract

- Replace the Deployments placeholder with a deployment list and detail view.
- Create a deployment from a selected registered model version and show its inactive/active state.
- Support activate/deactivate and explain preflight failures with safe messages.
- Create and rotate API keys with a one-time reveal/copy flow. After dismissal, the UI must not
  recover or display the plaintext again. List labels/prefixes/status/expiry and support revocation.
- Show the prediction URL, request schema and copyable examples without embedding secrets.
- Keep owner-bound data private and invalidate cached deployments/keys after mutations.

## P7-CP6 — Integration and Phase 7 exit

- Exercise one continuous real-browser lifecycle using real services: account registration, dataset
  upload/ingestion, experiment setup, worker-backed training, model registration, deployment creation
  from an immutable version, activation, one-time API-key display, real one-record Bearer prediction,
  key rotation and revocation, deactivation/reactivation, and confirmed dataset deletion.
- Verify the deployment UI's one-time key reveal remains transient, key-list responses remain
  secret-free, and the deletion preview names the deployment before its confirmed cascade removes
  both deployment and API-key access.
- Extend real-service inference activation coverage for missing and same-size tampered model artifacts;
  each must be rejected before the deployment can become active, and test artifacts must be restored
  in `finally` cleanup even when an assertion fails.
- Exercise concurrent key creation at a one-key limit and concurrent activation/deactivation calls
  against the same deployment. Assert serialized outcomes, bounded key count, and consistent final
  deployment state.
- Retain the existing unit/integration coverage for cross-owner access, wrong/unknown/revoked keys,
  cache byte/entry capacity, same-key single-flight loading, queue saturation, separate load and
  prediction timeout codes, oversized inputs, key-limit/grace semantics, and registration/deletion
  races. Add real-service coverage only where the existing tests do not already prove the contract.
- Preserve confirmed deletion impact fingerprints, owner isolation, deployment/API-key/event cascades,
  cache eviction, storage-journal guarantees and eventual file purge.
- Run full repository verification, migration downgrade/upgrade round-trip, real PostgreSQL/
  Redis/worker integration where relevant, the live Chromium workflow and hosted GitHub Actions.
- Remove only the uniquely identified disposable test stack and verify cleanup. Do not disturb the
  normal development stack or volumes.
- Record actual evidence in `PROGRESS.md`; Phase 7 closes only after explicit owner approval.

### Implementation and verification evidence (2026-12-31)

- Extended `frontend/e2e/auth-live.spec.ts` from the real dataset/training flow through the
  deployment UI. The browser creates an inactive deployment from the registered immutable version,
  creates and dismisses a one-time key, reloads to prove the plaintext is not recoverable, activates
  the deployment, and makes an actual authenticated prediction. It then rotates/revokes keys,
  verifies secret-free key-list responses and token behavior, deactivates/reactivates while checking
  prediction availability, and confirms dataset deletion after reviewing the deployment impact.
  The final checks confirm both deployment detail and its key-list endpoint return `404` after the
  confirmed cascade.
- Extended the real-service API integration test with missing-artifact and same-size tampered-
  artifact activation rejection. Original artifact bytes are restored in `finally`. Added a
  two-client key-creation race at a one-key limit and concurrent idempotent activation/deactivation
  requests against one deployment. Confirmed deletion also checks API-key and key-event rows cascade.
- Verification: backend + ML-engine unit tests **617 passed**; mypy checked **56 source files**;
  Ruff and Python formatting passed. The disposable PostgreSQL/Redis/API/worker stack passed the
  Alembic `0006` downgrade / `0009` upgrade round-trip and **26/26** real-service integration tests.
  The expanded live Chromium lifecycle passed **1/1** against those services. Frontend OpenAPI type
  consistency, Prettier, ESLint, TypeScript, **69 Vitest tests**, standard Playwright (**11 passed,
  1 live-service test skipped outside the stack**) and production build passed. The separate live
  Chromium test is the one end-to-end live result; the Vite large-chunk warning remains non-blocking.
- Disposable Compose project `mccarthy-stack-smoke-20261231-022140-27a0f42b` was removed. Verification
  found zero project containers, volumes, networks, tagged images, or retained override file. The
  regular development Compose project was not started or modified.
- CP6's implementation and evidence were committed and pushed in four separate one-file commits:
  `4d340ec` (real-service artifact/concurrency integration tests), `a70ecea` (live Chromium deployment
  lifecycle), `f629fb0` (deployment plan evidence) and `d482983` (progress evidence). The first hosted
  run, #215, passed Backend quality and Compose integration but exposed an asynchronous wait issue in
  one frontend test. The test was corrected to wait for the immutable-version selector; its focused
  suite passed **2/2**, and the full frontend suite passed **69/69**. The correction was pushed as
  `006f6485f3301817ca0c5b4d9a6642a3e803b19a`. GitHub Actions run #216 passed all three jobs:
  Backend quality, Frontend quality and Compose integration.
- The owner approved Phase 7 closure on 2026-12-31 after hosted CI passed. **P7-CP1 through P7-CP6
  are complete, pushed and CI-verified; Phase 7 is formally closed.**

## Change control

The ADRs and this plan constrain the phase. A change to artifact trust, API-key hashing, owner
isolation, concurrency/timeout semantics, cache invalidation or deletion behavior requires review
and an updated ADR before implementation. Each checkpoint is reviewed and approved separately;
the plan itself does not mean later checkpoints are implemented.
