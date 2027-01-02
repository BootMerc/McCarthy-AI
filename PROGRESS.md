# PROGRESS

- Phase 6 (experiments, model registry and deletion): **complete and owner-approved on 2026-12-30**.
  P6-CP1 through P6-CP6 are committed and pushed. CP6 is `2d618e46b3f2480b55240b81846f4f196c231110`;
  hosted GitHub Actions run #116 passed Backend quality, Frontend quality and Compose integration.
- P7-CP1 (deployment persistence and owner-scoped management API) is complete, owner-approved and
  pushed. Its final Playwright correction is `4b8ff01`; GitHub Actions run #152 passed all three jobs.
  P7-CP2 (deployment API-key lifecycle) is also complete, owner-approved and pushed as 18 separate
  one-file commits. Final commit `5008f76`; GitHub Actions run #170 passed Backend quality, Frontend
  quality and Compose integration. P7-CP3 (inference runtime and resource guards) is now complete,
  owner-approved and pushed as 17 separate one-file commits. Final commit `556c6e7`;
  GitHub Actions run #187 passed Backend quality, Frontend quality and Compose integration. P7-CP4
  (activation and public prediction API) is complete, owner-approved and pushed as 13 separate
  one-file commits. Final commit `f7a7483`; GitHub Actions run #200 passed all three jobs. P7-CP5
  (deployment frontend) is complete, owner-approved and pushed as 11 separate one-file commits.
  Final commit `f1d663c`; GitHub Actions run #211 passed Backend quality, Frontend quality and
  Compose integration. P7-CP6 (integration and Phase 7 exit) is now complete, owner-approved, pushed
  and CI-verified. Phase 7 (deployments and inference API) was formally closed on 2026-12-31. Final
  commit: `006f6485f3301817ca0c5b4d9a6642a3e803b19a`; GitHub Actions run #216 passed Backend quality,
  Frontend quality and Compose integration. See `docs/phase-7-deployment-plan.md` and ADR-0002.
  Phase 7 has no separate release version. The release sequence is Phase 8 `v0.9.0-beta`, followed
  by Phase 9 `v1.0.0`; neither release is tagged or published yet.
- P8-CP1 self-hosted runtime checkpoint (owner-approved and pushed to `origin/main` on 2026-12-31
  in 13 one-file commits; series tip `ba6a606`): Compose builds and starts the production React frontend in an unprivileged Nginx
  container on `127.0.0.1:3000` by default. Nginx serves the SPA and proxies same-origin `/api/*`
  requests to FastAPI while stripping the `/api` prefix. The API trusts forwarded client addresses
  only from the frontend's fixed IP on a dedicated Compose bridge subnet; database, Redis and
  application storage remain in persistent named volumes. README quickstart, architecture, security
  notes and the Phase 8/9 release mapping have been updated for the self-hosted model.
- Self-hosted runtime verification: frontend TypeScript, ESLint and **69 Vitest tests** passed; the
  production frontend Docker image built; `docker compose config --quiet` and PowerShell parsing
  passed. An isolated stack using the built API, test and frontend images started with PostgreSQL,
  Redis, migrations, API, both workers and Nginx healthy. The migration downgrade/upgrade round-trip
  passed; the real-service integration suite passed **26/26**; the live Chromium dataset, training and
  artifact lifecycle passed **1/1** through the Nginx same-origin proxy. Direct HTTP checks returned
  200 for the frontend health endpoint and SPA, and the proxied API returned `{"status":"live"}`.
  All containers, networks, volumes, tagged images and the temporary Compose override for isolated
  project `mccarthy-stack-smoke-20261231-060901-615995b8` were removed and cleanup was verified. The
  regular development Compose project was not started or modified. BuildKit's final API provenance
  metadata step did not return in the local smoke-script invocation, so the already-exported images
  were started and verified directly with the script's isolated Compose configuration. The smoke
  script's frontend health probe now uses `curl.exe` for Windows PowerShell 5.1 compatibility.
- P8-CP2 governance and security checkpoint was owner-approved and pushed on 2026-12-31 in one
  combined commit, `f8b72db6e4b805a51365a05367fc554938a9c374` (20 files; 12,071 insertions and 35
  deletions). It added the Apache-2.0 license, contribution/conduct/security policies, dependency
  notices, license inventory, secret/history audit evidence and package metadata. GitHub Actions
  run #53031008658 passed Backend quality, Frontend quality and Compose integration.
- P8-CP2 security audit: Gitleaks v8.30.1 scanned 319 commits, including 21 formerly unreachable
  local commits. Four generic-api-key heuristic matches were verified as synthetic configuration
  or test values and fingerprint-allowlisted. A repeat history scan and a tracked/untracked source
  scan reported zero unresolved findings. GitHub secret scanning has zero alerts. Python and
  frontend third-party dependency license scope and exceptions are documented in
  `docs/third-party-licenses.md`.
- P8-CP2 GitHub controls are now active: private vulnerability reporting, secret scanning, push
  protection, Dependabot alerts and security updates. The patched `minimatch@11.0.31` dependency
  update is reflected in the remote graph and Dependabot alert #1 is fixed. Main branch protection allows direct pushes for owner-approved checkpoint changes while retaining
  the Backend quality, Frontend quality and Compose integration checks, linear history, and protections
  against force pushes and branch deletion. Pull requests remain optional; review conversations must
  still be resolved when a pull request is used.
- P8-CP3 backup, restore and upgrade workflows are complete and merged to `main` as squash commit
  `b1144d7` (PR #2). The implementation includes a PostgreSQL custom-format backup paired with a
  `storage_data` archive and SHA-256 manifest; guarded restore with staged storage rollback, Redis
  cleanup and Alembic migration; and fast-forward-only upgrades with a pre-upgrade backup. The
  operations runbook documents secrets, encryption, recovery boundaries, queue/lease recovery,
  major-version limits and rollback. Storage archive tests cover path traversal, unsafe symlinks,
  duplicate entries, round-trip fidelity and injected-failure rollback.
- P8-CP3 local verification passed: **625 Python tests**, **69 frontend tests**, Ruff, formatting,
  mypy across 58 source files, frontend ESLint/typecheck/OpenAPI consistency, Prettier, production
  build, Compose configuration validation, PowerShell parsing, backend wheel inspection and
  `git diff --check`. The live Docker drill exercised backup, restore and upgrade in isolated
  resources; PostgreSQL and storage contents were restored, Redis was cleared, and the API/frontend
  returned healthy. The existing development database, Redis and storage volumes were not modified.
- P8-CP3 hosted CI run #226 passed Backend quality, Frontend quality and Compose integration on the
  compatibility-fix head. PR #2 is closed and merged; `main` points to `b1144d7`.
- P8-CP4 beta release gate, version synchronization and release automation are complete, owner-
  approved and squash-merged to protected `main` as `5f9363d993cfb51e82a76855547387a34fc166a3`
  (PR #3). `VERSION` is the canonical SemVer source (`0.9.0-beta`); Python workspace metadata maps
  it to PEP 440 `0.9.0b0`, npm metadata and the lockfile use the SemVer string, and FastAPI reports
  the same public version. The validator checks every version surface and an optional exact Git
  tag. The release workflow reuses full CI and creates a GitHub prerelease with generated notes only
  after all gates pass and the tag points to a commit on `main`. Local verification passed: **628
  Python tests**, **69 frontend tests**, **11 Playwright tests** (one opt-in live test skipped),
  Ruff format/lint, mypy across 59 files, version/tag validation, Prettier, TypeScript, OpenAPI
  consistency, production frontend build, Compose configuration and PowerShell parsing. Hosted CI
  runs #228 (push) and #229 (pull request) both passed Backend quality, Frontend quality and Compose
  integration; GitGuardian also passed. No `v0.9.0-beta` tag, GitHub Release or container image has
  been created.
- P8-CP5 (ML-framework scope and task-contract decision) is complete and owner-approved on
  2027-01-02. Accepted ADR-0015 keeps both the tabular PyTorch MLP and Hugging Face text
  classification out of `v0.9.0-beta`; revisit either only after beta feedback identifies a concrete
  workload and a reproducible benchmark justifies the added complexity. No framework dependency,
  adapter, model format or runtime change was introduced. The approved change was fast-forwarded
  directly to `main` as `b72c0ea`; hosted Actions runs #231 (push) and #232 (pull request) both passed
  Backend quality, Frontend quality and Compose integration. PR #4 was closed after the fast-forward;
  no beta tag or release was created.
- P8-CP6 (final beta-readiness and integration checkpoint) is complete on 2027-01-02. Candidate
  source revision `2636f215e8b570db0038c621f7b33103f0e4de03` was rehearsed from a fresh clone at
  `C:\Dev\mccarthy-ai\.cp6-clean-checkout`. `uv sync --locked --all-packages`, `npm ci` and the
  full `scripts/verify.ps1` gate passed: **628 Python tests**, **69 Vitest tests**, **11 Playwright
  tests passed / 1 opt-in live test skipped**, Ruff, mypy across 59 source files, TypeScript, ESLint,
  Prettier, generated OpenAPI consistency, production frontend build, Compose validation and
  PowerShell parsing. The opt-in real-service Chromium workflow also passed separately.
- P8-CP6 real-service evidence: isolated project `mccarthy-stack-smoke-20270102-041542-37538412`
  reached healthy PostgreSQL, Redis, API, frontend and both workers with Alembic at
  `0009_deployment_api_keys`. The PostgreSQL/Redis/worker integration suite passed **26/26**. The
  live browser lifecycle covered signup/login, dataset upload/preparation, two worker-backed runs,
  comparison, model registration/version append and ZIP export, deployment activation, API-key
  rotation/revocation, prediction, confirmed deletion, profile/password changes and sign-out-
  everywhere. Migration downgrade to `0006_training_lifecycle` and upgrade back to `0009` preserved
  seeded owner, dataset, dataset-version and training-job records. A storage marker survived restart
  of the API, frontend and both workers.
- P8-CP6 recovery evidence: `backups/cp6-rehearsal` contained a **63,220-byte PostgreSQL dump** and
  **4,789-byte storage archive** (92 entries); manifest sizes and SHA-256 hashes matched. The
  destructive restore succeeded only against the isolated project, flushed Redis, applied migrations
  to `0009_deployment_api_keys` and returned all services healthy. The upgrade rehearsal created a
  second verified pre-upgrade backup (63,546-byte database dump and 4,732-byte storage archive), ran
  `git pull --ff-only`, rebuilt the images and returned all services healthy. Its previous/current
  source SHA was identical (`2636f21`), so this CP6 invocation tested the no-op fast-forward/rebuild/
  start path; P8-CP3 remains the separate code-transition upgrade drill.
- P8-CP6 cleanup was verified: the isolated project's seven containers, three volumes, two networks,
  three test-image tags and temporary Compose override were removed. The normal development volumes
  `mccarthy-ai_postgres_data`, `mccarthy-ai_redis_data` and `mccarthy-ai_storage_data` remained
  present and were not used by the rehearsal.
- P8-CP6 version, governance and hosted checks: `scripts/check_release_version.py` passed and
  accepted `v0.9.0-beta`; npm reports `0.9.0-beta`. The Apache-2.0 license, Contributor Covenant,
  contribution/security policies, frontend third-party notices and the 2026-12-31 dependency-license
  inventory were reviewed. No dependency or lockfile changed after CP5. The CP2 Gitleaks history
  audit and GitHub security-control evidence remain current; the disposable `.env` and backups were
  ignored/untracked. Hosted GitHub Actions push runs [#236](https://github.com/BootMerc/McCarthy-AI/actions/runs/53232553151)
  and [#237](https://github.com/BootMerc/McCarthy-AI/actions/runs/53233047350) passed Backend quality,
  Frontend quality and Compose integration on candidate SHA `2636f21`.
- P8-CP6 found no blocker for the documented self-hosted beta scope. Accepted production-hardening
  limitations remain in `docs/security.md`: HTTPS ingress and secure-cookie/proxy configuration,
  operator host/secret hardening, monitoring/capacity/incident response, MFA/email verification/
  account recovery, operational audit logging, malware scanning and storage encryption-at-rest.
  Backup archives are not encrypted by the scripts and must be stored with the separate `.env` and
  secrets in protected encrypted storage. CP6 does not authorize a `v0.9.0-beta` tag, GitHub Release
  or container publication; these still require separate owner approval.
- P7-CP1 implementation: added an inactive-by-default deployment record tied to one immutable
  model version, enforced the owner/version relationship with a composite foreign key, added
  case-insensitive per-owner name uniqueness, and implemented owner-scoped create/list/detail
  endpoints. Public responses omit private artifact storage details.
- P7-CP1 deletion safety: model-version, model, experiment and dataset confirmed-deletion previews
  now enumerate affected deployments. The list participates in the signed impact fingerprint, and
  both shared and dataset-specific confirmation UIs show deployments before confirmation. Real
  integration tests verify the corresponding database cascades.
- P7-CP1 verification: backend unit suite **429 passed**; isolated PostgreSQL migration downgrade/
  upgrade round-trip passed; isolated real-service integration suite **26 passed**; live Chromium
  workflow **1/1 passed**; full frontend suite **67 passed**. Production-code mypy checked 55 files
  with no issues; backend Ruff, frontend TypeScript/ESLint/Prettier, generated OpenAPI drift and
  production build passed. `git diff --check` is part of the final review. The build still emits
  the existing non-blocking Vite large-chunk advisory.
- P7-CP1 hosted closure: commit `4b8ff019fbbd9dd604d00e3a2bf20570f21313f7` is synchronized on
  `main`; GitHub Actions run #152 passed Backend quality, Frontend quality and Compose integration.
- P7-CP2 added deployment-scoped API-key and secret-free lifecycle-event models, migration
  `0009_deployment_api_keys`, 256-bit key generation with `API_KEY_PEPPER` HMAC-SHA-256 digests,
  owner-scoped create/list/revoke/rotate APIs, show-once responses, immediate revocation and
  configurable grace rotation. Backend unit tests passed **444**; Ruff, formatting and production-code
  mypy (58 files) passed. Frontend OpenAPI types match FastAPI; TypeScript, ESLint, Prettier,
  **67 frontend tests** and production build passed. Against isolated PostgreSQL/Redis, migration
  `0009` applied and downgraded to `0006` then upgraded to `0009` while preserving owner data;
  **26/26 real-service integration tests** and the live Chromium flow **1/1** passed. The disposable
  stack `mccarthy-stack-smoke-20261231-000204-0acbd1c6` was removed with zero remaining containers,
  volumes or networks; its images and override file were also removed. The regular development
  Compose project was untouched. The 18 individual file commits are pushed; GitHub Actions run #170
  passed Backend quality, Frontend quality and Compose integration.
- P7-CP3 added a
  database-snapshot-bound verified artifact loader, schema-derived raw feature contract, byte/entry-
  bounded single-flight LRU, global/per-deployment admission control, deferred slot release after 504
  timeouts, separate load and prediction deadlines, pre-parse prediction body-size middleware,
  iterative string-length checks and cache eviction hooks for revocation and confirmed deletion.
  The full backend + ML-engine unit suites passed **603 tests**; the focused CP3 suite passed **44**.
  Ruff, formatting, `git diff --check` and production-code mypy (65 files) passed. Against the
  isolated real-service stack, migration downgrade/upgrade passed, **26/26 integration tests** passed
  and live Chromium passed **1/1**. Disposable project `mccarthy-stack-smoke-20261231-004659-83d1dd4d`
  was cleaned and verified to have zero containers, volumes or networks; its images and override
  file were removed. The regular development Compose project was untouched. OpenAPI type consistency
  and documentation formatting passed. The 17 one-file commits are pushed; final commit `556c6e7`;
  GitHub Actions run #187 passed all three jobs.
- P7-CP4 added owner-controlled activation and deactivation, with verified artifact loading and a
  synthetic schema-derived self-check before the active state is committed. The versioned
  `/v1/deployments/{id}/predict` endpoint authenticates only a deployment-scoped Bearer API key,
  rechecks it while holding the deployment lifecycle lock, validates exactly one raw-feature record,
  and returns finite JSON-safe predictions plus supported classification scores. Deactivation and
  key lifecycle operations retain the cache invalidation guarantees.
- P7-CP4 verification: full Python backend + ML-engine unit suite **617 passed**; focused inference,
  runtime, application and deployment unit tranche **49 passed**; Ruff, Python formatting and mypy
  (56 source files) passed. Frontend OpenAPI type generation/check, Prettier, ESLint, TypeScript,
  Vitest (**67 tests**) and production build passed (existing Vite large-chunk advisory remains).
  Against disposable PostgreSQL/Redis/API/worker services, migration downgrade/upgrade passed,
  **26/26 real-service integration tests** passed, and live Chromium passed **1/1**. These integration
  tests include activation, idempotent activation, successful prediction, browser-cookie-only and
  wrong/revoked-key rejection, feature/type/string/body validation, deactivation and reactivation.
  Disposable project `mccarthy-stack-smoke-20261231-011919-0d261f51` was manually removed after the
  script could not receive its interactive cleanup confirmation; zero containers, volumes and
  networks remained, both uniquely tagged images and the override file were removed, and the
  regular development Compose project was not touched. CP4's 13 one-file commits were pushed; final
  commit `f7a7483`. GitHub Actions run #200 passed Backend quality, Frontend quality and Compose
  integration.
- P7-CP5 replaces the Deployments placeholder with an owner-scoped deployment list and detail view.
  The UI creates deployments from exact registered model versions, activates/deactivates them,
  manages API-key creation/rotation/revocation, and displays plaintext keys only in a transient
  one-time reveal panel with copy and permanent dismissal. Secret-bearing create/rotate responses
  are kept in local component state only; controls that issue or revoke keys are disabled while a
  secret is being revealed. The detail view shows the prediction URL, derives the raw feature schema
  from the immutable version's experiment configuration and source dataset profile, and provides
  copyable JSON and cURL examples with a placeholder key. The app sidebar now includes deployment
  counts and deployment-detail page context.
- P7-CP5 verification: OpenAPI generated-type consistency, Prettier, ESLint and TypeScript passed;
  Vitest passed **69 tests across 14 files**, including deployment creation, activation/deactivation,
  one-time secret handling, rotation/revocation, prediction guidance and sidebar totals. The
  production build passed with the existing non-blocking Vite large-chunk advisory. Playwright
  passed **11 tests** with the one `@live` service-dependent test skipped by design outside the
  isolated real-service stack. The owner approved CP5 on 2026-12-31; its 11 files were committed and
  pushed separately, final commit `f1d663c`. Hosted GitHub Actions run #211 passed all three jobs.
- P7-CP6 implementation and local verification are complete. The live
  Chromium flow now runs the full dataset-ingest, worker-training, model-registration, deployment,
  one-time API-key, real Bearer prediction, key rotation/revocation, deactivation/reactivation and
  confirmed deletion lifecycle. The deletion preview must disclose the deployment, and the test
  verifies the deployment and its API-key endpoint are no longer available after the confirmed
  dataset cascade. The browser test also proves that a dismissed plaintext key is not restored by
  reload and that key-list responses do not expose either current or predecessor secrets.
- P7-CP6 added real PostgreSQL-backed activation checks for missing artifacts (`artifact_missing`)
  and same-size modified artifacts (`artifact_integrity_mismatch`); both are rejected before the
  deployment can activate, with exact artifact bytes restored in `finally`. It also races two key
  creations against a one-key deployment limit (exactly one succeeds) and two concurrent activation
  requests followed by two deactivation requests (all idempotent responses and persisted final state
  agree). Confirmed deletion now asserts that deployment API-key and lifecycle-event rows cascade.
- P7-CP6 verification: full backend + ML-engine unit suite **617 passed**; Ruff, Python formatting,
  and production-code mypy (**56 source files**) passed. Against disposable PostgreSQL/Redis/API/
  worker services, Alembic downgrade to `0006` and upgrade to `0009` preserved owner data, and the
  real-service integration suite passed **26/26** including the new artifact and concurrency cases.
  The expanded live Chromium workflow passed **1/1** against the same real services. Frontend
  OpenAPI generated-type consistency, Prettier, ESLint, TypeScript, Vitest (**69 tests across 14
  files**), standard Playwright (**11 passed, 1 live-service test skipped by design outside the
  stack**) and production build passed. The separate real-services live browser test passed 1/1.
  The build retains the existing non-blocking Vite large-chunk advisory.
- Disposable project `mccarthy-stack-smoke-20261231-022140-27a0f42b` was removed and verified to
  have zero containers, volumes, networks or tagged images; its temporary override file was also
  removed. The regular development Compose project was not started or modified. CP6's four
  implementation/evidence files were committed and pushed individually (`4d340ec`, `a70ecea`,
  `f629fb0`, `d482983`). Run #215 exposed one asynchronous frontend-test query; the test now waits for
  the model-version selector with `findByLabelText`. The focused deployment tests passed **2/2** and
  the full frontend suite passed **69/69**. The one-file correction was committed as
  `006f6485f3301817ca0c5b4d9a6642a3e803b19a`; GitHub Actions run #216 passed Backend quality,
  Frontend quality and Compose integration. The owner approved Phase 7 closure on 2026-12-31.
  **Phase 7 is complete and formally closed.**
- The latest Overview/sidebar frontend cleanup was pushed separately as `450995d` after Phase 6
  closure; it does not change Phase 6 or Phase 7 backend behavior.
- Phase 5 was owner-approved and formally closed on 2026-12-27. P5-CP1 through
  P5-CP6 are owner-approved and pushed. Phase 4 was owner-approved and closed on 2026-12-24; all six
  checkpoints are committed and pushed. See `docs/phase-4-experiment-plan.md` and
  `docs/phase-5-training-plan.md` for their accepted exit evidence.
- P4-CP1 (dataset exploration) was owner-approved and pushed to `main` as `8d18c5f`
  (`feat(datasets): add dataset exploration views`).
- P4-CP1 implementation: added visual summary metrics, inferred column-type composition,
  per-column missing-value rates, selectable bounded categorical-frequency bars, and numeric
  minimum/maximum summaries to the ready dataset-version detail view. The existing preview,
  column-detail table, version selection, upload/version and confirmed-deletion flows remain.
  This is frontend-only; no API endpoint, database migration, generated schema, or dependency was
  added. Numeric range cards are explicitly ranges, not histograms; categorical counts are labelled
  as bounded ingestion-time values.
- P4-CP1 verification: full frontend suite 23 passed; TypeScript, ESLint, Prettier, generated OpenAPI
  type consistency and production Vite build passed. Playwright passed 9 tests with the live-service
  test skipped by design outside the isolated stack. `git diff --check` passed. Five new profile
  summary/empty-state tests and the existing dataset detail flow cover the explorer.
- P4-CP2 implementation: replaced the Experiments placeholder with a landing page and connected
  **Create New Project** from both the dashboard and Experiments page to the authenticated wizard.
  The wizard selects an owner-scoped dataset and ready version, defines classification/regression
  and a target column, and reviews the draft. Draft values survive step navigation; changing the
  dataset/version clears dependent choices. It uses existing API endpoints and makes no write call,
  database migration, Projects table, experiment save, or training-job request.
- P4-CP2 verification: 28 frontend tests passed across five files, including five new wizard tests;
  TypeScript, ESLint, Prettier, generated OpenAPI type consistency, and the production Vite build
  passed. The Vite build reported a non-blocking large-chunk advisory. No backend files or API schema
  changed. Hosted CI and Playwright were not run for this checkpoint.
- P4-CP2 was owner-approved and pushed to `main` as `acde7b2`
  (`feat(experiments): add experiment setup wizard`).
- P4-CP3 implementation: added a fourth wizard step for feature inclusion/exclusion, duplicate-row
  removal, per-feature missing-value strategies, categorical encoding and explicit ordinal category
  ordering. The target is always excluded from features, suspicious date/time, identifier-like and
  likely free-text columns start excluded with reasons, and review summarizes the draft. The
  configuration remains client-side only; no API, database, training or inference behavior changed.
- P4-CP3 verification: five feature-configuration helper tests and six wizard tests passed; the
  full frontend suite passed 34 tests. Python unit tests passed 336 with 21 deselected; Ruff,
  mypy, frontend TypeScript/ESLint/Prettier, OpenAPI consistency, production build, Compose config,
  and `git diff --check` passed. Playwright passed 9 tests with one live-service test skipped by
  design outside the isolated stack. The Vite build retains its non-blocking large-chunk advisory.
- P4-CP3 was owner-approved and pushed to `main` as `89aba48`
  (`feat(experiments): add feature and cleaning configuration`).
- P4-CP4 implementation: added a fifth wizard step for reproducible train/test allocation, an
  optional separately reported validation split, random seed, and classification stratification
  preconditions. The wizard detects a known singleton target class from complete profile counts and
  requires the user to explicitly disable stratification; incomplete bounded counts remain unknown
  and are marked for a preparation-time check. Added ADR-0005 sparse-input compatibility metadata
  and tested rejection rules for KNN, Linear Regression, and Ridge options. The setup screen warns
  about selected identifier-like features and explicitly defers target-identical/near-perfect
  predictor detection until row-level preparation, where the audit must use training rows only.
  This remains client-side configuration only; no API, database, persistence, model execution or
  training behavior changed.
- P4-CP4 verification: full frontend suite 44 passed across 7 files; TypeScript, ESLint, Prettier,
  generated OpenAPI type consistency, production Vite build and `git diff --check` passed. The Vite
  build retains its non-blocking large-chunk advisory. No backend files or API schema changed; Python
  tests, Playwright, Docker Compose and hosted CI were not run for this frontend-only checkpoint.
  CP4 was subsequently owner-approved and pushed in four commits ending at `96079bb`.
- Phase 3 remains complete: P3-CP1 through P3-CP6 are owner-approved, committed and pushed. CP5
  hosted CI follow-up `feb6bdd` passed all three jobs in run #16; CP6 local verification included
  336 Python unit tests, 21 real PostgreSQL/Redis/worker integration tests and one live Chromium
  dataset-lifecycle test. The isolated CP6 resources were removed and verified; the normal
  development stack and its volumes were untouched.
- P3-CP4 (dataset library and detail UI) was owner-approved and pushed as `8d2a3cb`
  (`feat(datasets): add dataset library UI and previews`).
- P3-CP3 (ingestion engine and worker) was owner-approved on 2026-12-21 and pushed as `a6961f2`.
  Hosted GitHub Actions run #13 passed all three jobs on follow-up commit `1573568` after the
  Compose integration step received `API_PROXY_TARGET=http://127.0.0.1:8000`.
- P3-CP2 (secure upload and dataset API) was owner-approved and pushed as `cd60bf4`
  (`feat(datasets): add authenticated dataset upload API`).
- P3-CP1 (dataset-domain persistence) was owner-approved on 2026-12-19 and committed/pushed as
  `5276b9c` (`feat(datasets): add dataset lifecycle persistence`).
- Phase 2 was owner-approved and completed on 2026-12-19. P2-CP5 was committed and pushed as
  `778d66839419b05fa4333e99f80a720bc7a1a977`; hosted GitHub Actions run #8 passed all three jobs.
  `scripts/verify.ps1` passed, including 289 Python tests, 10 frontend tests and 9 Playwright tests
  (the live test is intentionally skipped outside the isolated stack). `scripts/stack-smoke.ps1`
  passed against disposable real PostgreSQL/Redis services: 12 integration tests and 1 live
  Chromium authentication test passed.
- The later McCarthy logo change was pushed as `1b8bde177e3abbadadc24138bd04cf8da8e3f96c`;
  hosted GitHub Actions run #9 passed backend quality, frontend quality and Compose integration.
- P2-CP3 (authentication API and account settings) is implemented, technically verified,
  committed and pushed as `9e75adb`; P2-CP1 is pushed as
  `a46c93d6a60d76e4bb524c3b5122026c802fd9e8`; P2-CP2 is pushed as `93cf94a`.
- Phase 1 is complete. Its CP5 implementation is pushed as
  `134c677fb1b17c6d956daadf2df790874443f826`. The owner approved CP4 and CP5 as recorded below.
- CP1 remains completed. Its implementation was committed as `86d95e4`; the later documentation
  update is `b0dd631` (see the CP1 completion evidence and handoff notes).
- CP1 evidence in short: the corrections were verified in the owner's run of 2026-12-04, except
  for the git-state criterion (see Known issues). The documentation round of 2026-12-05 was
  written. The commit, the staging, the push, the clean tree and the checks after the round are
  verified from the terminal output of 2026-12-06, supplied and reviewed in the ChatGPT project
  review. The commit's file list, hash, branch and push also agree with the repository, read by
  the assistant (see CP1 completion).
- Last completed Phase 2 checkpoint: P2-CP5 (owner-approved 2026-12-19, committed and pushed).

## Evidence states

| State    | Meaning                                                                     |
| -------- | --------------------------------------------------------------------------- |
| written  | The file exists. No command has been run for it.                            |
| verified | The command, its exit status and its output were seen.                      |
| failed   | The output was seen and did not pass.                                       |
| reported | The owner states that it passed. The output was not shown to the assistant. |
| not run  | Nothing has been done yet.                                                  |

## Phase 2 / P2-CP3 — authentication API and account settings

**Status: implemented, technically verified, committed and pushed.** The implementation adds the eight
approved `/auth` endpoints, a default-deny application dependency with the explicit health/CSRF/
registration/login public allowlist, CSRF enforcement on unsafe methods, PostgreSQL-backed account
operations, Redis-backed login/registration throttling, generic registration/login outcomes,
session rotation and revocation, and OpenAPI coverage. Frontend screens and route protection remain
for P2-CP4.

Files written:

- `backend/mccarthy_api/accounts/dependencies.py` — default-deny authentication and CSRF checks.
- `backend/mccarthy_api/accounts/router.py` — CSRF bootstrap, registration, login, current user,
  logout, sign-out-everywhere, profile update and password change.
- `backend/mccarthy_api/app.py` — global request guard, Redis lifecycle, auth router and stable
  structured authentication errors; API documentation routes are disabled so the public surface
  remains the approved allowlist.
- `backend/tests/unit/test_app.py` — OpenAPI route coverage.
- `backend/tests/unit/test_observability.py` — explicitly bypasses the auth guard in synthetic
  error-envelope tests so those tests remain scoped to observability rather than API authorization.
- `backend/tests/integration/test_auth_api.py` — real PostgreSQL/Redis API flows, concurrent
  duplicate registration, generic login errors, CSRF and default-deny checks.
- `pyproject.toml` and `uv.lock` — `httpx2` added to the development group for FastAPI `TestClient`
  integration coverage, avoiding Starlette's `httpx` fallback deprecation warning.
- `frontend/src/lib/api/schema.d.ts` — regenerated from the updated FastAPI OpenAPI schema.
- `docs/phase-2-authentication-plan.md` — checkpoint status advanced to P2-CP3.

Evidence:

| Item                                  | State    | Notes                                                                                                          |
| ------------------------------------- | -------- | -------------------------------------------------------------------------------------------------------------- |
| Dependency lock/sync                  | verified | `uv lock`, `uv sync --all-packages`, and `uv lock --check` passed; 77 packages resolved.                       |
| Generated frontend API types          | verified | `npm run api:types` and `npm run api:types:check` passed; the generated schema is current.                     |
| Ruff format and lint                  | verified | The complete repository check reports 60 files formatted and `All checks passed!`.                             |
| Mypy                                  | verified | `uv run mypy` passed: no issues in 19 source files.                                                            |
| Python unit tests                     | verified | Full default suite: 289 passed, 12 deselected.                                                                 |
| Frontend checks                       | verified | Prettier, ESLint, TypeScript, OpenAPI drift check, Vitest (2 passed) and production build passed.              |
| Compose and whitespace                | verified | `docker compose config --quiet` and `git diff --check` passed.                                                 |
| FastAPI TestClient warning            | verified | Import passed with `StarletteDeprecationWarning` configured as an error after adding `httpx2`.                 |
| PostgreSQL/Redis auth API integration | verified | Owner-run command passed: 5 tests in `backend/tests/integration/test_auth_api.py`; output supplied 2026-12-18. |
| Playwright browser tests              | not run  | The verification script was run with `-SkipE2E`; browser tests remain for the final integration gate.          |
| Owner progression decision            | reported | After CP3 was pushed, the owner instructed work to proceed to P2-CP4 on 2026-12-18.                            |

## Phase 2 / P2-CP4 — frontend authentication and account experience

**Status: implemented, technically verified and owner-approved.** The frontend now
has registration and login screens, Remember me, password visibility, client-side validation,
structured API errors, a module-memory-only CSRF token, credentialed same-origin requests, current-
user session queries, protected routes and safe internal return paths. The workspace displays the
authenticated user's details and provides current-session sign-out. Settings supports display-name
updates, password changes and sign-out-everywhere. Email is displayed read-only because email
change was not part of the approved CP4 API.

Files written or changed:

- `frontend/src/lib/api/client.ts` — same-origin credentials, CSRF request header, cached error
  envelope parsing, stale-token invalidation and protected-request 401 expiry event.
- `frontend/src/lib/api/csrf-token.ts` — in-memory CSRF token provider; no browser persistence.
- `frontend/src/features/auth/auth-api.ts` — typed API functions, CSRF bootstrap/refresh, and
  explicit manual-resubmit behavior after a stale-CSRF rejection.
- `frontend/src/features/auth/auth-session.tsx` — current-user query, protected/public route
  guards, expiry monitor and safe return-path validation.
- `frontend/src/features/auth/auth-shell.tsx`, `login-page.tsx`, `register-page.tsx` and
  `settings-page.tsx` — shared accessible auth layout, account forms and feedback states.
- `frontend/src/app/router.tsx` — public authentication routes and protected workspace routes.
- `frontend/src/components/layout/app-shell.tsx` — authenticated account details and sign-out menu.
- `frontend/src/features/auth/auth-pages.test.tsx` — component/API middleware tests.
- `frontend/e2e/auth.spec.ts` — browser coverage for registration, normal and remembered cookies,
  password changes, profile updates, sign-out, expiry and external redirect rejection.
- `frontend/e2e/workspace.spec.ts` — updated workspace smoke test with an authenticated mock API.

Verification evidence:

| Check                              | State    | Observed result                                                                                                                                                               |
| ---------------------------------- | -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `scripts/verify.ps1 -SkipE2E`      | verified | Exit 0; Python 289 passed / 12 deselected, frontend 10 passed, formatting, Ruff, mypy, ESLint, TypeScript, OpenAPI drift, build, Compose config and whitespace checks passed. |
| Frontend Playwright                | verified | `npm run test:e2e -- --workers=1`: 9 Chromium tests passed, including the existing workspace smoke test.                                                                      |
| Frontend build                     | verified | 2,484 modules transformed; JavaScript 437.67 kB (138.16 kB gzip), CSS 46.47 kB (8.88 kB gzip).                                                                                |
| CSRF handling                      | verified | Unit test confirms a stale token is refreshed and the rejected unsafe request is not replayed; another confirms protected-request 401 expiry signaling.                       |
| Browser token storage              | verified | Browser tests confirm the session cookie is HttpOnly and inaccessible through `document.cookie`; component test confirms no local-storage token is written.                   |
| Real PostgreSQL/Redis browser flow | not run  | Reserved for P2-CP5; the CP4 Playwright tests use an intercepted API.                                                                                                         |
| Owner review/approval              | approved | The owner approved CP4 by directing work to proceed to CP5 on 2026-12-18.                                                                                                     |

No commit or push was made for P2-CP4. The pre-existing root `HANDOFF.md` remains untracked and was
not modified. The README and `.env` were not modified.

## Phase 2 / P2-CP5 — security integration and Phase 2 exit gate

**Status: implemented, technically verified and owner-approved (2026-12-19).** The isolated
stack smoke now exercises the backend integration suite and a real Chromium browser against the
same disposable PostgreSQL/Redis-backed API. The live browser flow covers registration, manual
login, HttpOnly session-cookie rotation, profile update, password change, remembered re-login and
sign-out-everywhere. `docs/security.md` now describes the implemented controls and explicitly lists
remaining product and deployment limitations.

Files written or changed:

- `frontend/e2e/auth-live.spec.ts` — one real-service browser flow, skipped during ordinary E2E
  runs unless the isolated-stack runner explicitly enables it.
- `frontend/vite.config.ts` — configurable same-origin API proxy target for the isolated API port.
- `frontend/playwright.config.ts` — prevents reusing an unrelated Vite server for the live test.
- `scripts/stack-smoke.ps1` — builds the shared backend image once, starts a unique disposable
  Compose project, runs backend integration and live Chromium tests, then removes only that
  project's containers, network and volumes after exact-name confirmation.
- `docs/security.md` — updated Phase 2 implementation status, session/cookie/CSRF/rate-limit
  behavior and remaining production/product limitations.
- `docs/phase-2-authentication-plan.md` — records CP4 approval and CP5 evidence.
- `PROGRESS.md` — this checkpoint's files, results and owner-review state.

Verification evidence:

| Check                                         | State    | Observed result                                                                                                                                                                                                                                                    |
| --------------------------------------------- | -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `scripts/verify.ps1`                          | verified | Exit 0; lock/sync, Ruff format/lint, mypy, Python 289 passed / 12 deselected, frontend formatting, ESLint, TypeScript, OpenAPI drift, Vitest 10 passed, production build, Playwright 9 passed / 1 intentionally skipped, Compose config and whitespace all passed. |
| Isolated Compose build and startup            | verified | Shared backend image built; PostgreSQL and Redis became healthy; Alembic migrations completed; API readiness passed; both Celery workers became healthy.                                                                                                           |
| Real-service backend integration              | verified | `scripts/stack-smoke.ps1`: 12 integration tests passed in 12.07 seconds against the disposable PostgreSQL/Redis/worker stack.                                                                                                                                      |
| Live Chromium authentication                  | verified | 1 real-browser test passed in 4.1 seconds against the isolated API; registration, login, profile, password change, remembered cookie and sign-out-everywhere covered.                                                                                              |
| Isolated resource cleanup                     | verified | The exact generated Compose project name was confirmed; its containers, network and three disposable volumes were removed. No existing project volumes were targeted.                                                                                              |
| Security documentation                        | verified | `docs/security.md`, the Phase 2 plan and `PROGRESS.md` pass the final repository Prettier and whitespace checks.                                                                                                                                                   |
| Hosted GitHub Actions on CP5 candidate commit | verified | Run #8 passed backend quality, frontend quality and Compose integration on commit `778d66839419b05fa4333e99f80a720bc7a1a977`.                                                                                                                                      |
| Owner review/approval                         | approved | The owner explicitly approved P2-CP5 on 2026-12-19; Phase 2 is complete.                                                                                                                                                                                           |

P2-CP5 was committed and pushed as `778d66839419b05fa4333e99f80a720bc7a1a977`. The pre-existing
root `HANDOFF.md` remains untracked and was not modified. The README and `.env` were not modified.

## Phase 3 / P3-CP1 — dataset domain and persistence

**Status: implemented, technically verified and owner-approved; committed and pushed as `5276b9c`.**
This checkpoint creates the persistence foundation only. It does not implement upload endpoints,
file storage, parsing, Parquet generation, worker execution or frontend dataset workflows.

Files written or changed:

- `backend/mccarthy_api/datasets/models.py` — `Dataset`, `DatasetVersion`, `IngestionJob` and
  `StorageDeletion` SQLAlchemy models with ownership, lifecycle, version and storage-key constraints.
- `backend/migrations/versions/0003_datasets_ingestion.py` — migration after the Phase 2 account
  schema; downgrade removes the four Phase 3 tables in dependency order.
- `backend/migrations/env.py` — registers dataset metadata with Alembic.
- `backend/tests/unit/test_dataset_models.py` — schema, relationship, index and PostgreSQL DDL
  contract tests.
- `backend/tests/unit/test_migrations.py` — verifies the Phase 2 and Phase 3 migration chain.
- `backend/tests/integration/test_services.py` — updates the schema integration checks to expect
  the Phase 3 head and dataset tables.
- `backend/tests/integration/test_dataset_persistence.py` — real PostgreSQL checks for uniqueness,
  digest/state constraints, atomic lifecycle invariants and deletion-journal survival after owner
  cascade.
- `docs/phase-3-dataset-plan.md` — Phase 3 design contract and checkpoint gates.
- `docs/architecture.md`, `docs/development_roadmap.md` and `docs/phase-2-authentication-plan.md` —
  status and architecture documentation corrections.

Verification evidence:

| Check                                           | State    | Observed result                                                                                                                                                 |
| ----------------------------------------------- | -------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Ruff formatting                                 | verified | 64 Python files already formatted.                                                                                                                              |
| Ruff lint                                       | verified | All checks passed.                                                                                                                                              |
| Mypy                                            | verified | No issues in 21 source files.                                                                                                                                   |
| Python unit suite                               | verified | 295 passed, 13 integration tests deselected.                                                                                                                    |
| `scripts/verify.ps1 -SkipE2E`                   | verified | Exit 0; backend and frontend checks, 295 Python tests, 10 frontend tests, API type drift, production frontend build, docs formatting and Compose config passed. |
| Isolated PostgreSQL migration and schema checks | verified | `scripts/stack-smoke.ps1` applied the Phase 3 migration; `alembic check`, temporary-schema downgrade/upgrade and lifecycle constraints passed.                  |
| Real PostgreSQL/Redis integration suite         | verified | 13 integration tests passed in 11.91 seconds, including dataset version, digest/format/state, ownership-cascade and storage-journal checks.                     |
| Live Chromium regression                        | verified | 1 real-browser authentication test passed in 5.2 seconds against the isolated API.                                                                              |
| Isolated resource cleanup                       | verified | Exact project name confirmed; its 6 containers, network, 3 temporary volumes and tagged image were removed.                                                     |
| Frontend tests/build                            | verified | Vitest 10 passed; TypeScript and production Vite build passed. No frontend source was changed.                                                                  |
| Git whitespace and documentation formatting     | verified | Prettier and `git diff --check` passed after final documentation updates.                                                                                       |
| Owner review/approval                           | approved | Owner approved P3-CP1 on 2026-12-19. The changes were committed and pushed as `5276b9c`.                                                                        |

The schema was applied only to the disposable CP1 smoke database and a temporary PostgreSQL test
schema, not the normal development database. The disposable smoke resources were removed. No
`.env`, README or existing database volume was changed. The pre-existing root `HANDOFF.md` remains
untracked and untouched.

## Phase 3 / P3-CP2 — secure upload and dataset API

**Status: implemented, technically verified and owner-approved; committed and pushed as `cd60bf4`.**

Files written or changed:

- `backend/mccarthy_api/datasets/storage.py` — filename normalization, private root/path validation,
  random staging files, bounded chunk copy, SHA-256, per-file size/per-user quota/free-space checks,
  fsync, atomic publish and failed-transaction cleanup.
- `backend/mccarthy_api/datasets/middleware.py` — caps upload request bytes before Starlette spools
  multipart content.
- `backend/mccarthy_api/datasets/router.py` — owner-scoped list/detail/rename, initial dataset
  upload, immutable version upload and authenticated `/system/limits` endpoint. Jobs are persisted
  as queued; there is no Celery dispatch or parsing in this checkpoint.
- `backend/mccarthy_api/app.py` — registers upload middleware and dataset/system routers.
- `backend/pyproject.toml`, `uv.lock` — add `python-multipart` as a locked dependency.
- `frontend/src/lib/api/schema.d.ts` — regenerated from the FastAPI OpenAPI schema.
- `backend/tests/unit/test_dataset_storage.py` — storage/filename/hash/quota/path/cleanup tests.
- `backend/tests/integration/test_dataset_api.py` — real-service tests for uploads, versions,
  ownership isolation, quota, file/request limits, multipart abuse and global queue admission.

Verification evidence:

| Check                                  | State    | Observed result                                                                                                                                                               |
| -------------------------------------- | -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Ruff formatting/lint                   | verified | 71 Python files formatted; all Ruff checks passed.                                                                                                                            |
| Mypy                                   | verified | No issues in 24 source files.                                                                                                                                                 |
| Python unit suite                      | verified | 305 passed, 17 integration tests deselected.                                                                                                                                  |
| `scripts/verify.ps1 -SkipE2E`          | verified | Exit 0 after final CP2 source change: frontend formatting/lint/type-check, API types, Vitest 10, production build, docs formatting and Compose config also passed.            |
| Real PostgreSQL/Redis integration      | verified | 17 passed in 14.69 seconds, including create/version/list/detail/rename, queued job persistence, isolation, byte and quota limits, multipart validation and queue saturation. |
| Live Chromium                          | verified | 1 authentication regression passed in 4.3 seconds against isolated API.                                                                                                       |
| Isolated stack lifecycle               | verified | Migration, API readiness and both worker health checks passed; exact project cleanup removed 6 containers, network, 3 volumes and tagged backend image.                       |
| Git whitespace                         | verified | `git diff --check` passed.                                                                                                                                                    |
| Hosted GitHub Actions on CP2 candidate | not run  | CP2 is uncommitted; the base branch's latest hosted run (#9) predates CP2.                                                                                                    |

CP2 boundaries at the time of its review: the API accepts only one file per multipart request and
validates the filename extension; internal file signature checks and parsing were deferred to CP3.
It writes raw files and stores queued ingestion jobs. Dataset UI is CP4; deletion-impact and storage
purge are CP5. The `.env`, README, normal database/volumes and pre-existing untracked `HANDOFF.md`
were not modified.

## Phase 3 / P3-CP3 — ingestion engine and worker

**Status: implemented and technically verified; awaiting owner review/approval.** No CP3 commit or
push has been made. Hosted GitHub Actions has not run against this uncommitted candidate.

Files written or changed:

- `backend/mccarthy_api/datasets/ingestion.py` — defensive CSV/XLSX/XLS source validation, streaming
  text-first parsing, header normalization, type inference, row/column checks, bounded profiling,
  batched Zstandard Parquet output, raw digest rechecks and private atomic snapshot publication.
- `backend/mccarthy_api/tasks/ingest.py` — atomic PostgreSQL job claims, task-ID-bound heartbeats,
  completion/failure/retry state transitions, stale lease recovery and durable job dispatch.
- `backend/mccarthy_api/datasets/models.py` and
  `backend/migrations/versions/0004_ingestion_dispatch.py` — retry/dispatch timestamps, lookup index
  and Parquet byte-size metadata/invariant.
- `backend/mccarthy_api/celery_app.py`, `backend/mccarthy_api/core/settings.py` and `compose.yaml` —
  Celery task registration, periodic Beat dispatcher, bounded retry/lease settings and ingest-worker
  Beat startup.
- `backend/mccarthy_api/datasets/storage.py` and `datasets/router.py` — free-space guard for derived
  artifacts, Parquet metadata in API responses and combined raw-plus-Parquet storage quota.
- `backend/tests/unit/test_dataset_ingestion.py` — CSV/XLSX parsing, type inference, identifier
  preservation, malformed CSV, size/row/column bounds, digest checks and snapshot output.
- `backend/tests/integration/test_dataset_ingestion_worker.py` — real API uploads on the shared
  storage volume, worker processing, malformed-file failure, duplicate delivery and stale-worker
  recovery against PostgreSQL/Redis.
- `backend/pyproject.toml` and `uv.lock` — `python-calamine` and PyArrow production dependencies;
  `httpx` is development-only for the integration test.
- `backend/tests/unit/`, `backend/tests/integration/`, `.env.example`, `scripts/stack-smoke.ps1` and
  generated `frontend/src/lib/api/schema.d.ts` — settings, migration, service, Compose and API
  contract coverage/updates.
- `docs/phase-3-dataset-plan.md`, `docs/architecture.md`, `docs/security.md` and
  `docs/development_roadmap.md` — CP3 implementation, evidence and boundaries.

Verification evidence:

| Check                                  | State    | Observed result                                                                                                                       |
| -------------------------------------- | -------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Ruff lint                              | verified | `uv run ruff check .` passed.                                                                                                         |
| Mypy                                   | verified | `uv run mypy` passed with no issues.                                                                                                  |
| Python unit suite                      | verified | 329 passed; 18 integration tests are exercised separately by the isolated stack.                                                      |
| Dependency lock                        | verified | `uv lock --check` passed.                                                                                                             |
| Alembic migration                      | verified | Isolated migration service applied `0004_ingestion_dispatch` successfully.                                                            |
| PostgreSQL/Redis worker integration    | verified | 18 passed in 25.48s, including real upload-to-worker processing, Parquet persistence, malformed CSV, duplicate delivery and recovery. |
| Live Chromium regression               | verified | 1 authentication test passed in 10.3s against the isolated API.                                                                       |
| Frontend API types and checks          | verified | API types generated and matched OpenAPI; TypeScript, ESLint, Vitest 10 and Vite production build passed.                              |
| Isolated resource cleanup              | verified | Exact CP3 project confirmed; its 6 containers, network, 3 temporary volumes and uniquely tagged image were removed.                   |
| Git whitespace                         | verified | `git diff --check` passed.                                                                                                            |
| Hosted GitHub Actions on CP3 candidate | not run  | CP3 remains uncommitted; hosted CI has not run against these changes.                                                                 |

CP3 boundaries: Excel currently reads only the first worksheet. A numeric Excel cell with a
display-only custom number format for leading zeroes may be returned as a number; identifiers that
must retain leading zeroes should be stored as text. The XLSX fixture exercises text identifiers;
a legacy binary `.xls` fixture is not yet included. Malware scanning, encryption-at-rest, production
storage isolation, backup/restore and retention require operational review. Dataset UI is CP4;
safe deletion and storage reconciliation are CP5; full Phase 3 acceptance remains CP6.
The `.env`, README, normal database/volumes and pre-existing untracked `HANDOFF.md` were not modified.

## Phase 3 / P3-CP4 — dataset library and detail UI

**Status: owner-approved, committed and pushed as `8d2a3cb`.** The `/datasets` placeholder was
replaced by an authenticated dataset library, upload workflow, dataset details, rename, immutable
version uploads, version history, ingestion state, bounded Parquet preview and column profile.

Verification recorded at approval: 329 backend tests passed; 18 PostgreSQL/Redis integration tests
and one live Chromium authentication test passed in the isolated stack. Frontend 15 Vitest tests,
9 Playwright tests (one intentionally skipped outside the live stack), type checking, lint, OpenAPI
type drift, formatting and production build passed. The six test containers, isolated network,
three disposable volumes and uniquely tagged image were removed after exact project-name approval.

## Phase 3 / P3-CP5 — safe deletion and storage reconciliation

**Status: owner-approved, implemented, technically verified, committed and pushed.** After the owner
stopped the normal development stack, the isolated project started successfully and passed real
PostgreSQL/Redis/worker and live-browser checks. The owner then confirmed the exact project name;
all isolated resources were removed and their absence verified. Initial hosted CI run #15 exposed a
missing local-only `.env` in the backend quality job. The CI-only follow-up `feb6bdd` added the
same `.env.example` setup used by the local verification script; hosted run #16 passed all three jobs.

Implemented:

- `backend/mccarthy_api/datasets/deletion_tokens.py` signs a canonical impact fingerprint with
  HMAC-SHA-256 using a protocol-specific subkey derived from `SECRET_KEY`, bound to the authenticated
  owner and dataset, with a five-minute expiry.
- `backend/mccarthy_api/datasets/router.py` adds the owner-scoped, no-store deletion-impact endpoint
  and a confirmed cascade. It locks the owner and dataset, then ingestion jobs before versions to
  match the worker lock order. Stale/expired tokens and queued/running jobs return `409` with fresh
  impact; no rows or files are deleted on those paths. A successful transaction journals every raw
  upload and Parquet snapshot before cascading the dataset/version/job rows.
- `backend/mccarthy_api/tasks/storage.py` processes due journal entries in bounded batches, uses
  idempotent file removal, and retries transient storage failures with capped exponential backoff.
  Beat schedules purge work every 30 seconds and orphan reconciliation daily.
- `backend/mccarthy_api/datasets/reconcile.py` runs at ingest-worker startup, on demand, and daily.
  It scans `.staging`, `raw` and `parquet`, ignores symlinks, preserves referenced files, requires a
  24-hour grace period and removes at most 500 orphan files per pass. Fresh staging files are kept;
  stale `.part` files left by interrupted processes are removed.
- `backend/mccarthy_api/tasks/ingest_worker.py` runs reconciliation before exec'ing the existing
  Celery ingest worker. `compose.yaml` now starts the ingest container through this entrypoint.
- The frontend deletion review displays versions, statuses, job counts, file counts and bytes,
  blockers and expiry; it requires an explicit checkbox. A stale response replaces the impact and
  clears confirmation, requiring the owner to review and confirm again.
- Added unit tests for signed-token binding/expiry/tampering, deletion retries, reconciliation
  limits and exclusions, worker startup ordering, and Beat task registration. Added PostgreSQL API
  integration cases for foreign-owner access, stale token rejection, successful journal-and-purge,
  active-job blocking, and old-orphan reconciliation.

Observed local verification:

| Check                               | State    | Result                                                                                                                                                       |
| ----------------------------------- | -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Ruff / formatting                   | verified | `uv run ruff check .` passed; `uv run ruff format --check .` passed with 85 files already formatted.                                                         |
| Mypy                                | verified | `uv run mypy` passed with no issues in 31 source files.                                                                                                      |
| Backend unit suite                  | verified | 336 passed; 21 integration tests deselected.                                                                                                                 |
| Lockfile / Compose / whitespace     | verified | `uv lock --check`, `docker compose config --quiet` and `git diff --check` passed.                                                                            |
| Frontend                            | verified | OpenAPI type drift, Prettier, TypeScript, ESLint, 18 Vitest tests and production build passed.                                                               |
| Mocked-API Playwright               | verified | 9 passed, 1 live-service test intentionally skipped.                                                                                                         |
| PostgreSQL/Redis/worker integration | verified | Final rerun: 21 passed in 23.27s against isolated PostgreSQL/Redis and both workers; includes deletion, purge and reconciliation cases.                      |
| Live Chromium                       | verified | Final rerun: 1 passed in 6.4s against the isolated API.                                                                                                      |
| Isolated resource cleanup           | verified | Exact project `mccarthy-stack-smoke-20261221-023946-5047a2de`: six containers, three volumes, network, image and override removed. Normal project untouched. |
| Hosted GitHub Actions               | verified | Run #15 exposed missing test environment setup; CI-only follow-up `feb6bdd` fixed it and run #16 passed all three jobs.                                      |

## Phase 3 / P3-CP6 — integration and Phase 3 exit gate

**Status: owner-approved, implemented, technically verified, committed and pushed as `ee4efe4`;
hosted CI run #17 is queued.** The owner confirmed the exact isolated project name for cleanup and
requested the push. Cleanup was completed and independently verified: zero containers, volumes,
network, image or temporary override remain for that project. The normal development project was
not changed. The existing API integration suite already covered upload limits,
per-user quota, ownership isolation, malformed input, stale-worker recovery/retry, stale deletion
confirmation, active-job blockers and orphan reconciliation. CP6 closes the remaining end-to-end
gaps by exercising the browser lifecycle and proving that a real API deletion is consumed by the
running ingest worker.

Implemented:

- `backend/tests/integration/test_dataset_ingestion_worker.py` now deletes each real dataset through
  the owner-scoped API after processing. It waits for the live ingest worker to mark all five
  expected deletion-journal rows done (three raw uploads and two Parquet snapshots), then verifies
  the deleted datasets are no longer accessible.
- `frontend/e2e/auth-live.spec.ts` now continues beyond registration/login through dataset upload,
  worker processing, ready state, preview (including leading-zero identifiers), column profile,
  dataset-library navigation, deletion-impact review, explicit acknowledgement and confirmed
  deletion. Existing account-settings, password-change, Remember me and sign-out assertions remain.
- `scripts/stack-smoke.ps1` describes the expanded real Chromium authentication and dataset-lifecycle
  flow in its console output.

Observed local verification:

| Check                               | State    | Result                                                                                                                       |
| ----------------------------------- | -------- | ---------------------------------------------------------------------------------------------------------------------------- |
| Python unit suite                   | verified | 336 passed; 21 integration tests deselected in the unit-only run.                                                            |
| Ruff / mypy / formatting            | verified | Ruff lint and format passed; mypy reported no issues in 31 source files.                                                     |
| Frontend quality                    | verified | Prettier, ESLint, TypeScript, OpenAPI drift, 18 Vitest tests and production build passed.                                    |
| PostgreSQL/Redis/worker integration | verified | 21 passed in 25.65s; includes API-triggered cascade and actual worker completion of all five file-purge journal entries.     |
| Live Chromium lifecycle             | verified | 1 passed in 14.7s against the isolated API and real workers; upload, ready preview/profile and confirmed deletion succeeded. |
| Regular Playwright suite            | verified | 9 passed; the separate real-service browser test is intentionally skipped outside the isolated stack.                        |
| Compose / whitespace                | verified | Compose configuration and `git diff --check` passed.                                                                         |
| Isolated resource cleanup           | pending  | Exact project `mccarthy-stack-smoke-20261221-030706-ee79694b` is running pending the owner's exact-name confirmation.        |

The regular `mccarthy-ai` development project was already stopped and was not changed. The `.env`
file and pre-existing untracked `HANDOFF.md` were left untouched; `HANDOFF.md` remains untracked and
was excluded from the commit. Phase 3 is complete following owner approval; Phase 4 may now be
planned as the next phase, but implementation should begin at its own reviewed checkpoint.

## Phase 1 checkpoints

| Checkpoint              | Scope                                                                         | State                                                                                                                                                                                                                                                                                                                                                     |
| ----------------------- | ----------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| CP0                     | Read-only preflight                                                           | reported: approved by the owner after their own run, output not shown to the assistant. Exception recorded: Docker memory, which the owner raised afterwards (see the facts table).                                                                                                                                                                       |
| CP1                     | Repository baseline and toolchain                                             | completed: approved by the owner, committed as `86d95e4` and pushed to `origin/main`. The commit and the push are verified from the terminal output of 2026-12-06 (ChatGPT project review) and agree with the repository, read by the assistant (see CP1 completion). The three rows below keep the evidence for its parts.                               |
| CP1 baseline            | Repository baseline and toolchain                                             | reported: the owner ran the baseline checks on Windows and states that they passed (see below). Output not shown to the assistant.                                                                                                                                                                                                                        |
| CP1 corrections         | Package rename, settings changes, documentation corrections                   | verified: eight of the nine commands met their pass criteria in the owner's run of 2026-12-04, with the output seen (see Testing results). The ninth, `git status`, did not match its criterion (see Known issues).                                                                                                                                       |
| CP1 documentation round | Verification map, implementation-status wording, accepted design decisions    | written on 2026-12-05 and included in the CP1 commit. After it and before the commit, `git diff --stat` showed `11 files changed, 451 insertions(+), 102 deletions(-)`, and the affected commands (Ruff format, Ruff lint and `git diff --check`) passed: verified from the terminal output of 2026-12-06 (ChatGPT project review, see the last section). |
| CP2                     | Backend core and database                                                     | completed: verified, approved, committed and pushed (`e1b1108`)                                                                                                                                                                                                                                                                                           |
| CP3                     | Containers and workers                                                        | completed: technically verified and approved by the owner on 2026-12-14                                                                                                                                                                                                                                                                                   |
| CP4                     | Frontend skeleton                                                             | completed: implemented, technically verified and owner-approved on 2026-12-15                                                                                                                                                                                                                                                                             |
| CP5                     | CI, local verification, isolated stack smoke, remaining docs and Phase 1 exit | completed: local verification, isolated stack integration and hosted GitHub Actions passed; owner-approved 2026-12-17                                                                                                                                                                                                                                     |

## CP1 completion

The owner reported on 2026-12-06 that CP1 was approved, committed as `86d95e4` and pushed to
GitHub. The evidence below is split by source, so that the terminal output of the ChatGPT
project review, the assistant's own verification, the assistant's reads of the repository and
what was not rerun stay apart.

**Verified, from the terminal output of 2026-12-06.** The complete original PowerShell output
was supplied and reviewed in the ChatGPT project review, and the owner reviewed it
independently. The output is in that review, not in the assistant's conversation. Where the
assistant could read the same fact from the repository, the entry says so.

- Commit creation with hash `86d95e4` (agrees with the repository, see below).
- Exactly 13 staged files, the 11 modified files and the two new `__init__.py` files (the
  commit's change set in the repository is the same 13 paths, see below).
- `git diff --cached --check` exited 0.
- All 13 files listed by `git show --stat --oneline HEAD` (agrees with the repository).
- `git status --short -uall` printed nothing after the commit.
- The branch was `main` (agrees with `.git/HEAD`).
- The push to `origin/main` succeeded and the branch status was synchronized (`main` and
  `origin/main` hold the same hash in `.git`).
- After the documentation round, `uv run ruff format --check .`, `uv run ruff check .` and
  `git diff --check` passed.
- Before the commit, after the documentation round, `git diff --stat` showed
  `11 files changed, 451 insertions(+), 102 deletions(-)`. The 11 files match the 11 modified
  files in the commit's trees (agrees with the repository); the line counts rest on the output.

**Verified (assistant), from the owner's run of 2026-12-04.** The commands, exit statuses and
output are in Testing results.

**Read by the assistant from the repository on 2026-12-06.** The assistant read plain files in
`.git` and decoded loose objects in its own sandbox. That is not a git command. GitHub was not
queried.

- `.git/HEAD` names the branch `main`, and `.git/refs/heads/main` holds
  `86d95e4de79d58473e7c4f03237032bfbae89ee5`, which matches `86d95e4`.
- The reflog entry of that commit carries the message "feat: establish backend configuration
  and architecture boundaries" and is timed 2026-12-06 12:17:05 (UTC+2). The commit before it
  is `8a3950d`, "architecture boundary for the ML engine" of 2026-11-28.
- `.git/refs/remotes/origin/main` holds the same hash. The reflog of that ref records an
  "update by push" at 12:18:55 that moved `origin/main` from `4fcd783` to `86d95e4`. According
  to that reflog, the push therefore also published `8a3950d`, which had not been pushed before.
- The commit object was decoded, and the SHA-1 of its content equals its name. Its tree is
  `2a27350ce0d106a9929d7aeb18d67ac2eb0b254a`, its parent is `8a3950d`, and its message is
  "feat: establish backend configuration and architecture boundaries".
- The trees of the commit and of its parent were decoded, each with its SHA-1 checked against
  its id. They differ in exactly 13 paths: 11 modified files and two added files,
  `backend/mccarthy_api/__init__.py` and `backend/mccarthy_api/core/__init__.py`. These are the
  13 expected files, with none missing and none extra.
- `PROGRESS.md` in the commit is blob `64a7244af90d87a7caf583edf6a64c3d1e5f74b4`. That blob id
  equals the Git hash of the file that this update is diffed against.
- The real `.git/index` lists 34 tracked files. They are the same 34 paths as the directory
  listing of 2026-12-06, which leaves out the ignored directories `.venv`, `.git`, the caches and
  `node_modules`. So there are no untracked and no missing files. The index entry for
  `PROGRESS.md` is the committed blob, so nothing is staged for that file.

**Not rerun after the documentation-only changes.** `uv sync`, pytest, mypy and
`uv lock --check`, because the round changed Markdown only. Their evidence is still the owner's
run of 2026-12-04 (verified by the assistant). Nothing here claims that they were rerun.

## CP1 baseline checks run by the owner on Windows

Every result below is `reported`: the owner states that it passed, and the raw output was not
shown to the assistant. Pasting the output upgrades a result to `verified`. These runs happened
before the corrections, so they say nothing about the corrected files.

| Command                          | Result as reported | State    |
| -------------------------------- | ------------------ | -------- |
| `uv sync --all-packages`         | passed             | reported |
| Python version                   | 3.12.2             | reported |
| `uv run ruff check .`            | passed             | reported |
| `uv run ruff format --check .`   | passed             | reported |
| `uv run mypy`                    | passed             | reported |
| `uv run pytest -q`               | 158 passed         | reported |
| `git check-ignore -v .env .venv` | passed             | reported |
| `uv lock --check`                | passed             | reported |

## uv.lock

Generated by the owner's `uv sync` and read from the repository by the assistant. These are
facts about the file, not test results.

- 1,094 lines, 129,126 bytes, 69 packages, sha256
  `6ce3fd6a5dc6e9370ae9a2d4a0f6e64d87e176f42dc1c35ebd9433aabaa50cc8`
- `requires-python = "==3.12.*"`. Workspace members: `mccarthy-ai`, `mccarthy-backend`,
  `mccarthy-ml`.
- Resolved versions: fastapi 0.165.0, uvicorn 0.54.0, pydantic 2.14.4, pydantic-settings 2.16.3,
  sqlalchemy 2.1.9, alembic 1.20.1, psycopg 3.3.9 (psycopg-binary 3.3.9), celery 5.7.0,
  redis 8.1.0, pandas 3.1.1, numpy 2.5.5, scikit-learn 1.9.1, skops 0.16.0, xgboost 3.4.1
  (locked for the optional extra), mypy 2.4.1, pytest 9.2.0, ruff 0.17.6.
- The file was first read before the rename and read again while the corrections were being
  finished: size, hash, package count and versions are unchanged. `uv lock --check` passed in
  the owner's run of 2026-12-04 (`Resolved 69 packages`, exit 0), and `git status` does not
  list `uv.lock` as modified.

## Corrections change set

The code, tests and configuration are `verified` by the owner's run of 2026-12-04. The
documentation edits are `written`: no command checks their content.

- Rename `backend/app` to `backend/mccarthy_api`. The ML package stays `mccarthy_ml`. Updated to
  match: `backend/pyproject.toml` (`packages`), the root `pyproject.toml` (`known-first-party`
  and the mypy `files`) and `ml_engine/tests/test_boundary.py` (it forbids `mccarthy_api`).
- `backend/mccarthy_api/core/settings.py` rewritten:
    - `APP_ENV` is required, with no default. `.env.example` keeps `APP_ENV=development`.
    - New `API_KEY_PEPPER` setting. API-key hashes use it, not `SECRET_KEY`. The two secrets must
      differ. In production neither may be its placeholder and both need at least 32 characters.
      These checks do not prove randomness.
    - A memory budget may use at most 80% of its container limit. Exactly 80% is allowed.
    - `INFERENCE_LOAD_TIMEOUT_S` covers artifact loading and `INFERENCE_TIMEOUT_S` covers the
      prediction after a successful load. The settings expose
      `inference_max_warm_request_seconds` and `inference_max_cold_request_seconds`.
    - Validation runs the first time the settings are loaded with `get_settings()`.
    - `*_MB` means mebibytes (MiB) and Docker memory strings are binary, stated consistently.
- `backend/tests/unit/test_settings.py` rewritten.
- `.env.example` rewritten: 45 keys, with `API_KEY_PEPPER` and the new comments.
- Documentation: `README.md`, ADR-0001, ADR-0002, ADR-0009, ADR-0011, ADR-0012, ADR-0013 and
  this file. They record the secret roles and rotation, the separate deadlines, the 80% rule,
  the key limit counting keys inside their grace period, the units, the Docker memory facts,
  the version policy and the package names.

## Documentation round of 2026-12-05 (written, documentation only)

The owner accepted five design decisions (see Current) and approved a verification map. The
round changes Markdown files only. No Phase 2 or Phase 7 behavior was added to CP1.

- `PROGRESS.md`: the documented-only table gains a "How it will be verified" column and two
  rows (the CSRF HMAC and the API-key HMAC), and the Current section records the accepted
  decisions.
- `docs/adr/README.md`: a sentence says that Accepted does not mean implemented.
- ADR-0001 and ADR-0002: an `Implementation status` header line says that the decision is not
  implemented, and the Verification sections list the Phase 2 and Phase 7 acceptance criteria.
- Left unchanged in this round: every Python, TOML and lock file, `.env.example` and
  `README.md`. The comments about the two secrets in `settings.py` and `.env.example` describe
  what each setting is for.

## Repository contents

The directory tree was read again on 2026-12-05. It shows exactly the 34 files listed here and
no stray file.

- Root: `.editorconfig`, `.env.example`, `.gitattributes`, `.gitignore`, `.python-version`,
  `PROGRESS.md`, `README.md`, `pyproject.toml`, `uv.lock`
- Backend: `pyproject.toml`, `mccarthy_api/__init__.py`, `mccarthy_api/core/__init__.py`,
  `mccarthy_api/core/settings.py`, `tests/unit/test_settings.py`,
  `tests/unit/test_banned_imports.py`
- ML engine: `pyproject.toml`, `src/mccarthy_ml/__init__.py`, `src/mccarthy_ml/py.typed`,
  `tests/test_boundary.py`
- Documentation: `docs/adr/README.md` and ADR-0001 to ADR-0014
- At this 2026-12-05 snapshot, `backend/migrations/` was not present; CP2 has since added it.

## Documented versus implemented

Implemented in the repository. The corrected files are `verified` by the owner's run of
2026-12-04: Ruff, Ruff format, mypy and 183 tests passed.

| Item                                                                                                                                  | Where                                                     |
| ------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| Settings and limits: 45 settings, validation on first load, cross-field rules including the 80% rule, secret rules, `parse_memory_mb` | `backend/mccarthy_api/core/settings.py`, ADR-0009         |
| `.env.example` kept complete and equal to the defaults by tests                                                                       | `.env.example`, `test_settings.py`                        |
| Ban on the pickle family (Ruff `TID251`) and a test that proves the rule fires                                                        | root `pyproject.toml`, `test_banned_imports.py`, ADR-0004 |
| ML engine boundary test (no web-stack imports)                                                                                        | `ml_engine/tests/test_boundary.py`, ADR-0013              |
| uv workspace, Ruff, mypy strict and pytest configuration                                                                              | root and package `pyproject.toml`, ADR-0012               |

Documented only. None of this exists in code yet. Every row is an accepted design decision, not
working functionality. Nothing here is implemented in CP1 except the settings that the rows rely
on. The last column says how each row will be verified. A row marked "Not specified" has no
check in any ADR, and the plan for the checkpoint or phase that implements it must name one
before work on it starts.

| Item                                                                                                              | Documented in           | Arrives                                                                                     | How it will be verified                                                                                                                                                                                                                                                                                                       |
| ----------------------------------------------------------------------------------------------------------------- | ----------------------- | ------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| CSRF token: an HMAC of the session identifier keyed with `SECRET_KEY`, and no other use of `SECRET_KEY`           | ADR-0001                | Phase 2                                                                                     | Phase 2 tests must show that an unsafe request without a valid token is rejected, that a token fails when used with a different session, and that changing `SECRET_KEY` invalidates open tokens and leaves sessions valid.                                                                                                    |
| API-key hashing: an HMAC-SHA-256 of the key keyed with `API_KEY_PEPPER`, never `SECRET_KEY`                       | ADR-0002                | Phase 7                                                                                     | Phase 7 tests must show that the stored value is the pepper-keyed HMAC and never the secret, that changing the pepper invalidates every API key, and that changing `SECRET_KEY` does not.                                                                                                                                     |
| skops artifact module and compatibility gate                                                                      | ADR-0004                | Phase 5                                                                                     | The compatibility gate (ADR-0004, rule 4) runs every catalog algorithm option, dense and sparse, across the full preprocessing grid. It asserts identical predictions after a round trip, that the allowlist equals the types needed, and that the negative cases are refused.                                                |
| Ban on `trusted=True`                                                                                             | ADR-0004                | a rule only, not mechanized                                                                 | Not specified. No automated check exists, and the ADRs plan none.                                                                                                                                                                                                                                                             |
| CI enforcement of the import ban                                                                                  | ADR-0004                | CP5                                                                                         | `.github/workflows/ci.yml` runs `uv run ruff check .`; the hosted run must be observed before this control is marked verified.                                                                                                                                                                                                |
| Container-limit sum checked against Docker capacity                                                               | ADR-0009                | not enforced; CP2 adds PostgreSQL and Redis Compose limits, and CP4 adds the frontend limit | No automatic aggregate-capacity check exists; compare the configured container limits with Docker capacity.                                                                                                                                                                                                                   |
| Redis AOF and `noeviction`                                                                                        | ADR-0003, ADR-0009      | CP2                                                                                         | `backend/tests/integration/test_services.py` reads `appendonly`, `maxmemory`, `maxmemory-policy` and `aof_enabled` from the live Redis service. Owner output: integration test passed.                                                                                                                                        |
| Visibility timeout, atomic claim, heartbeat                                                                       | ADR-0003                | Phases 1, 3, 5                                                                              | ADR-0003 Verification: Phases 3 and 5 add ingest and training tests, including killing a worker mid-job. No separate check of the visibility timeout setting is specified.                                                                                                                                                    |
| `/system/limits`                                                                                                  | ADR-0009                | Phases 2 to 7                                                                               | Not specified. The decision implies a test that the endpoint returns the effective non-secret values and no secret.                                                                                                                                                                                                           |
| Error envelope                                                                                                    | ADR-0009 (error bodies) | CP2                                                                                         | Unit tests cover validation (`422`), HTTP (`404`) and unexpected (`500`) errors, including request-ID correlation and sensitive-detail redaction. Owner output: 12 app/observability tests passed.                                                                                                                            |
| `matrix_format`                                                                                                   | ADR-0005                | Phases 4, 5                                                                                 | ADR-0005 Verification: Phase 4 tests cover the rejection rules, and Phase 5 adds the dense/sparse matrix to the artifact gate.                                                                                                                                                                                                |
| Memory estimator                                                                                                  | ADR-0009                | Phases 4, 5                                                                                 | ADR-0009 Verification: the estimates are verified in Phases 4 and 5. Test files are not named.                                                                                                                                                                                                                                |
| Limit errors (`too_many_categories`, `too_many_features`, `memory_estimate_exceeded`)                             | ADR-0009                | Phases 4, 5                                                                                 | ADR-0009 Verification: the errors are verified in Phases 4 and 5. Test files are not named.                                                                                                                                                                                                                                   |
| Deadline errors (`504` with `artifact_load_timeout` or `prediction_timeout`)                                      | ADR-0002                | Phase 7                                                                                     | Phase 7 tests must show that a slow artifact load returns `504` with `artifact_load_timeout`, and that a slow prediction after a successful load returns `504` with `prediction_timeout`.                                                                                                                                     |
| Keys inside their grace period counting toward `API_KEYS_MAX_PER_DEPLOYMENT`, and `409` (`api_key_limit_reached`) | ADR-0002                | Phase 7                                                                                     | Phase 7 tests must show that a rotation with a grace period at the limit returns `409` with `api_key_limit_reached`, that keys inside their grace period count toward the limit while revoked keys and keys past their grace period do not, and that a rotation with grace 0 replaces the key at once and needs no free slot. |
| Alembic baseline in `backend/migrations/`                                                                         | ADR-0013                | CP2                                                                                         | `backend/tests/integration/test_services.py` applies `head` to real PostgreSQL, checks the Alembic revision and runs `alembic check` against `Base.metadata`; owner output: integration test passed.                                                                                                                          |

## Current

- Phase 1 is complete. CP5 passed the owner's local `scripts/verify.ps1` run, the isolated
  Docker stack smoke test (3 integration tests), and hosted GitHub Actions run #1
  (`49958244801`, all three jobs successful). The owner approved CP5 on 2026-12-17.
- Phase 2 is the next phase. The owner-approved authentication decisions and proposed internal
  checkpoints are documented in `docs/phase-2-authentication-plan.md`; ADR-0001 and ADR-0007 were
  amended to match. The owner approved P2-CP1 to begin on 2026-12-17. P2-CP1 is written and
  technically verified; owner review is pending. No Phase 2 authentication workflow is implied to
  exist yet.
- CP1 and CP2 are completed. CP2 was approved, committed and pushed as `e1b1108`; its final
  verification is recorded in the CP2 section below.
- CP3 implementation and technical verification are complete. The owner approved the checkpoint
  on 2026-12-14. The pre-existing untracked `HANDOFF.md` is preserved and excluded from the Docker
  build context.
- Accepted by the owner on 2026-12-05 as design decisions, not as implemented functionality:
  `SECRET_KEY` is exclusively the CSRF HMAC key (ADR-0001, Phase 2); `API_KEY_PEPPER`
  independently keys the API-key HMAC hash (ADR-0002, Phase 7); the error codes
  `artifact_load_timeout` and `prediction_timeout` (both `504`) and `api_key_limit_reached`
  (`409`) (ADR-0002, Phase 7). Their implementation stays assigned to those phases.
- Verification gaps: the rows marked "Not specified" in the documented-only table have no check
  in any ADR. The plan for the checkpoint or phase that implements each one must name its check
  before work on it starts.

## P2-CP1 implementation and verification

**State (2026-12-18):** implementation written, technically verified, owner-reviewed and approved for commit. This checkpoint adds persistence and configuration only. Login, registration, password
hashing, session middleware, CSRF enforcement, authorization dependencies and frontend auth remain
unimplemented and are assigned to later Phase 2 checkpoints.

**Implementation files**

- `backend/mccarthy_api/accounts/models.py` and `backend/mccarthy_api/accounts/__init__.py`:
  SQLAlchemy `User` and `UserSession` models. The schema enforces normalized unique emails,
  trimmed 4–50 character display names, non-empty encoded password hashes, unique 32-byte session
  token digests, anonymous-session ownership rules, expiry consistency and user-session cascading.
  It stores no raw session token, password, IP address or user-agent.
- `backend/migrations/versions/0002_accounts_sessions.py` and `backend/migrations/env.py`:
  Alembic migration and model metadata registration. The migration is reversible; integration tests
  exercise upgrade, downgrade and re-upgrade inside a uniquely named temporary PostgreSQL schema.
- `backend/mccarthy_api/core/settings.py` and `.env.example`: 15-day absolute timeout, remembered
  and anonymous session timeouts, 5-minute activity-write interval, login/registration rate-limit
  settings, a distinct `AUTH_RATE_LIMIT_PEPPER`, and an empty-by-default trusted proxy CIDR list.
- `backend/tests/unit/test_account_models.py`, `test_settings.py`, `test_migrations.py`,
  `test_celery.py` and `backend/tests/integration/test_services.py`: model/schema, configuration,
  migration-chain, isolated Celery settings and real-service migration lifecycle coverage.
- Private `.env` (ignored by Git): changed the absolute timeout from 168 to 360 hours and added a
  separately generated auth rate-limit pepper. Secret values were not displayed or added to Git.

**Observed verification**

| Check                              | Result                                                                                                                                                                                                                                                                          | State                |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------- |
| `scripts/verify.ps1`               | Exit 0. Python 261 passed / 4 integration tests deselected; Ruff, Ruff format, mypy (13 source files), frontend Prettier, ESLint, TypeScript, OpenAPI drift, Vitest (2 passed), production build, Playwright Chromium (1 passed), Compose config and `git diff --check` passed. | verified             |
| Isolated `scripts/stack-smoke.ps1` | Project `mccarthy-cp5-smoke-20261217-060053-3d7c4609`: images built; PostgreSQL and Redis healthy; migration exited 0; API readiness passed; both Celery workers healthy; all 4 integration tests passed in 8.50 seconds.                                                       | verified             |
| Migration lifecycle                | Against the isolated PostgreSQL service, upgrade to `head`, `alembic check`, downgrade to `0001_initial`, re-upgrade to `head` and a second `alembic check` all passed in a temporary schema that the test dropped.                                                             | verified             |
| PostgreSQL migration SQL           | `uv run alembic -c backend/migrations/alembic.ini upgrade head --sql` exited 0 and emitted DDL for both tables, constraints, foreign key and active-session index.                                                                                                              | verified             |
| Configuration load                 | Local settings loaded with 360 absolute hours, 21,600 remembered idle minutes, empty trusted-proxy list and a configured 48-byte auth pepper. Secret values were not printed.                                                                                                   | verified             |
| Lockfile                           | `uv lock --check` resolved 69 packages; no dependency or lockfile change was required for CP1.                                                                                                                                                                                  | verified             |
| Private environment                | `.env` remains ignored (`.gitignore` rule confirmed); its secret values were not staged.                                                                                                                                                                                        | verified             |
| Disposable stack cleanup           | The isolated test stack was removed after exact resource-name and project-label verification. No normal project container or volume was stopped, removed or migrated.                                                                                                           | removed and verified |

P2-CP1 is complete, approved, committed and pushed as `a46c93d`. `README.md` and the pre-existing
untracked `HANDOFF.md` remain untouched.

## P2-CP2 implementation and verification

**State (2026-12-18):** implementation and checkpoint verification are complete; owner review is pending. The checkpoint adds reusable security
services only; it does not add authentication routes, middleware, API authorization dependencies
or frontend behavior. Those remain assigned to P2-CP3 and P2-CP4.

**Implementation files**

- `backend/mccarthy_api/accounts/passwords.py`: Argon2id hashing and verification, NFC
  normalization, 15–128 Unicode-code-point validation, local blocklist checks, dummy verification
  hash and rehash detection/upgrade.
- `backend/mccarthy_api/accounts/common_passwords.txt`: small project-authored denylist
  (`mccarthy-curated-2026-12-18-v1`). It is a defensive baseline, not a complete breached-password
  corpus; no password is sent to an external service.
- `backend/mccarthy_api/accounts/sessions.py`: 256-bit random opaque tokens, SHA-256 token digests,
  anonymous/authenticated creation, session lookup and expiry, coalesced activity writes, login
  rotation, current/all-session revocation and cookie set/clear helpers.
- `backend/mccarthy_api/accounts/csrf.py`: session-bound HMAC-SHA-256 token generation and
  constant-time verification using `SECRET_KEY`.
- `backend/mccarthy_api/accounts/rate_limits.py`: atomic Redis rolling-window Lua scripts,
  separate login/registration counters, HMAC email pseudonyms, IP cooldown, progressive backoff,
  fail-closed Redis errors and trusted-proxy-aware client IP resolution.
- `backend/pyproject.toml` and `uv.lock`: add `argon2-cffi` and its locked transitive dependencies.
- `backend/tests/unit/test_auth_services.py`: password, session, cookie, CSRF, pseudonymization,
  proxy resolution and rate-limiter unit coverage.
- `backend/tests/integration/test_auth_rate_limits.py` and `test_auth_sessions.py`: real-Redis
  concurrency/counter checks and real-PostgreSQL session lifecycle checks.

**Observed verification**

| Check                                         | Result                                                                                                                                                                                                                                          | State    |
| --------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- |
| Argon2id benchmark                            | Five hashes at the approved baseline: median 0.038 s, range 0.033–0.046 s. Hash/verify passed; case-sensitive mismatch rejected.                                                                                                                | verified |
| Backend wheel contents                        | Built `mccarthy-backend` wheel and confirmed `common_passwords.txt` is included as package data.                                                                                                                                                | verified |
| `backend/tests/unit/test_auth_services.py`    | 27 passed.                                                                                                                                                                                                                                      | verified |
| `uv run pytest -q`                            | 288 passed, 7 integration tests deselected.                                                                                                                                                                                                     | verified |
| `scripts/verify.ps1`                          | Exit 0. Workspace sync/lock, Python formatting/lint/mypy, 288 Python tests, frontend formatting/lint/typecheck/OpenAPI drift, 2 Vitest tests, production build, 1 Playwright Chromium test, Compose config and `git diff --check` all passed.   | verified |
| `uv lock --check`                             | 73 packages resolved successfully; Argon2 dependencies are locked.                                                                                                                                                                              | verified |
| Auth-focused live integration                 | 3 passed: concurrent Redis registration limits, independent login counters, and PostgreSQL session lifecycle with migration, token digest, anonymous rotation and revocation.                                                                   | verified |
| Existing PostgreSQL/Redis service integration | 3 passed: connectivity, migration upgrade/downgrade/re-upgrade, schema check, Redis persistence and eviction policy.                                                                                                                            | verified |
| Full integration suite                        | 6 passed, 1 failed: the separate CP3 Celery worker smoke test had no workers running. Starting workers was blocked because the stale local backend image lacks migration 0002_accounts_sessions, and Docker could not reach GHCR to rebuild it. | blocked  |

P2-CP2 is not yet complete or owner-approved. `README.md`, private `.env`, and the pre-existing
untracked `HANDOFF.md` remain untouched.

## Phase 1 completion

- CP3: completed and approved by the owner on 2026-12-14 (see CP3 section).
- CP4: frontend skeleton (Vite, React, TypeScript 5.9, Tailwind, shadcn/ui), typed API client,
  OpenAPI drift check and tests.
- CP5: completed and approved by the owner on 2026-12-17. GitHub Actions CI,
  `scripts/verify.ps1`, `scripts/stack-smoke.ps1` (with destructive-cleanup safeguards),
  `docs/architecture.md`, `docs/development_roadmap.md`, `docs/security.md` and Phase 1 exit
  checks are implemented and verified (see CP5 evidence below).

## CP5 implementation and verification

**Implementation written and pushed on 2026-12-16; CP5 approved on 2026-12-17.** The files added
or updated for this checkpoint are:

- `.github/workflows/ci.yml`: separate backend, frontend and Compose integration jobs. The
  backend job runs the locked Python workspace, Ruff format/lint (including the pickle-family
  import ban), mypy and unit tests. The frontend job runs format, lint, typecheck, OpenAPI drift,
  workflow/documentation formatting, unit tests, production build and Playwright Chromium smoke.
  The integration job starts a unique CI Compose project, runs the real
  PostgreSQL/Redis/migration/worker tests and removes only that runner's disposable resources.
- `scripts/verify.ps1`: the local PowerShell quality gate, including Prettier checks for the
  workflow, README and three CP5 documents. It does not start or stop containers; its Compose
  step is configuration validation only.
- `scripts/stack-smoke.ps1`: an isolated local Compose test with unique project and image names,
  dynamically assigned loopback ports, reduced container limits, migration/API checks and real
  worker queue tests. It anchors commands to the repository root even when launched elsewhere,
  and refuses to run while the regular Compose project is running. Cleanup requires typing the
  exact generated project name; declining leaves the isolated stack intact.
- `docs/architecture.md`, `docs/development_roadmap.md` and `docs/security.md`: current architecture,
  phase acceptance plan, implemented controls, planned controls and production-readiness gaps.
- `README.md`: CP5 status, script usage and documentation entry points.

**Evidence observed during implementation.**

| Check                                                          | Result                                                                                                                                                                                                                                                                                                                                                | State                                                                              |
| -------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| Repository preflight                                           | `main` at `76161e6c8bd46f7ff9420884162f34508074c31f`, equal to `origin/main`; pre-existing `HANDOFF.md` left untouched                                                                                                                                                                                                                                | verified                                                                           |
| PowerShell parser                                              | Windows PowerShell 5.1.26100.10248 parsed both scripts after the final edits with no syntax errors                                                                                                                                                                                                                                                    | verified                                                                           |
| Docker engine / Compose                                        | Docker Engine `29.9.3`; Docker Compose `v5.7.1`                                                                                                                                                                                                                                                                                                       | verified                                                                           |
| Existing Compose configuration                                 | `docker compose --env-file .env -f compose.yaml config --quiet` exited 0                                                                                                                                                                                                                                                                              | verified                                                                           |
| Isolated Compose override                                      | Unique project name, unique prefixed volumes, replacement loopback ports, reduced service limits and Redis 192 MiB/AOF/noeviction override passed `docker compose config --quiet`; no containers were created                                                                                                                                         | verified                                                                           |
| Local full quality gate                                        | `scripts/verify.ps1` exited 0: uv lock/sync, Ruff format/lint, mypy (11 source files), pytest (203 passed, 3 integration tests deselected), frontend Prettier, project workflow/documentation Prettier, ESLint, TypeScript, OpenAPI drift, Vitest (2 passed), production build, Playwright Chromium (1 passed), Compose config and `git diff --check` | verified                                                                           |
| Workflow/document formatting and relative links                | Prettier checked `.github/workflows/ci.yml`, README and all three CP5 docs; all checked relative Markdown links in README, PROGRESS and the three new docs resolved                                                                                                                                                                                   | verified                                                                           |
| Integration test selection                                     | `pytest --collect-only` with the CI selector found all 3 integration tests                                                                                                                                                                                                                                                                            | verified; collection only, not service execution                                   |
| Smoke-script safety guard                                      | Launched from outside the repository; it refused the running default project with exit 1. Before/after Docker container and volume inventories were identical                                                                                                                                                                                         | verified                                                                           |
| Regular Compose project                                        | At the latest read-only inspection, `api`, `worker-ingest` and `worker-train` were running but unhealthy; `postgres` and `redis` were exited (255)                                                                                                                                                                                                    | verified; smoke test correctly refuses to overlap the remaining running containers |
| Isolated Compose override                                      | The script's override passed `docker compose config --quiet`; all three volumes resolved under the unique throwaway project name, and the API/workers received the reduced memory limits. No containers were started                                                                                                                                  | verified; configuration only                                                       |
| Isolated local stack integration                               | Disposable project `mccarthy-cp5-smoke-20261216-201224-d07257f0` built and started; PostgreSQL and Redis healthy, Alembic migration exited 0, API readiness passed, both workers healthy, and all 3 integration tests passed in 8.51 seconds                                                                                                          | verified                                                                           |
| Disposable-resource cleanup                                    | Exact project name was entered; all 6 containers, 3 project volumes, the network and the uniquely tagged image were removed. A subsequent Docker inventory check found no remaining resources with that project label; the normal `mccarthy-ai` volumes still exist                                                                                   | verified                                                                           |
| Normal Compose project after smoke test                        | Owner stopped the regular project before the smoke run. After cleanup, its containers remain stopped and its three named volumes (`postgres_data`, `redis_data`, `storage_data`) remain present                                                                                                                                                       | verified; data volumes preserved                                                   |
| GitHub Actions hosted run #1 (`49958244801`, commit `134c677`) | Backend quality, frontend quality and Compose integration jobs all completed successfully                                                                                                                                                                                                                                                             | verified                                                                           |
| Owner local verification (2026-12-17)                          | `scripts/verify.ps1` exited 0; 203 Python tests, 2 frontend tests and 1 Playwright test passed; lint, formatting, type checks, OpenAPI drift, build and Compose config passed                                                                                                                                                                         | verified from pasted terminal output                                               |
| Phase 1 exit and CP5 approval                                  | Owner approved CP5 on 2026-12-17 after reviewing the verification results                                                                                                                                                                                                                                                                             | completed                                                                          |

No production workflow, authentication, upload, model-training or inference feature is added by
CP5. Phase 1 is complete as a foundation milestone, not as a complete or production-ready product.
The CP5 implementation is pushed in commit `134c677`; this approval record is a local documentation
update and has not been committed or pushed.

## Known issues and risks

- Stray file at the repository root, `tatus --short --untracked-files=all` (31,056 bytes, a
  colored `git diff` that looks like the output of a mistyped command): removed by the owner,
  who reported the removal after the run of 2026-12-04. The assistant's directory listing of
  2026-12-05 no longer shows it. The assistant never edited it.
- Docstring discrepancy: the `settings.py` module docstring on disk was not the text the
  assistant wrote. Someone else had reworded it, and its closing quotes sat on the same line,
  which `ruff format --check` would flag. The pre-flighted text was restored, the first 12
  lines were read back and match it, and `ruff format --check` passed in the owner's run of
  2026-12-04. Who or what edited the file is not known, so other files may have changed
  outside the assistant's writes too. The reflog shows a rebase onto `origin/main` on
  2026-11-28, so changes made elsewhere and pushed to the remote can reach this working tree.
  That may be the source, but it is not confirmed.
- Git state, from `.git/HEAD` and the reflog read by the assistant on 2026-12-04 (the index and
  the remote were not inspected): the branch is `main`. The reflog shows an initial commit on
  2026-11-23, then five commits on 2026-11-28 between 18:41 and 19:16 (UTC+2) and a rebase onto
  `origin/main` at 19:08. So commits and a remote exist, and the earlier note "on `master` with
  no commits and no remote" is out of date.
- Uncommitted state. In the owner's `git status` of 2026-12-04 nothing was staged, and the
  status listed no `backend/app` entries and did not list `settings.py`, `test_settings.py`,
  `backend/pyproject.toml` or `test_boundary.py`, so those already matched the index. Modified:
  `.env.example`, `pyproject.toml`, `README.md`, `PROGRESS.md` and ADR-0001, 0002, 0009, 0011,
  0012 and 0013. Untracked: `backend/mccarthy_api/__init__.py`,
  `backend/mccarthy_api/core/__init__.py` and the stray file. In a later report the owner stated
  10 modified tracked files, the 2 untracked `__init__.py` files and no stray file (`reported`,
  output not shown). The documentation round of 2026-12-05 also modifies `docs/adr/README.md`,
  so 11 modified files were expected. Until the `__init__.py` files, `.env.example` and the
  root `pyproject.toml` were committed, HEAD was not the tree that the owner's checks ran on.
  The CP1 commit `86d95e4` holds exactly those 13 files (verified from the terminal output of
  2026-12-06, and read by the assistant from the commit's trees), and
  `git status --short -uall` printed nothing afterwards (verified from the same output), which
  ends this state (see CP1 completion).
- The owner's baseline results are `reported`. The raw output of the baseline run was never
  shown. The output of the corrections' run was shown on 2026-12-04.
- `env_file=".env"` is relative to the working directory, and `extra="ignore"` silently
  ignores typos in `.env`.
- The import ban covers import statements only. It does not catch `pandas.read_pickle`,
  `numpy.load(..., allow_pickle=True)`, `importlib` or `__import__`, or `torch.load`. CP5 now wires
  `ruff check .` into the CI workflow, but the hosted run is pending. The `trusted=True` rule in
  ADR-0004 is documented, not mechanized.
- The sum of the container limits against Docker capacity is documented but not enforced. Three
  limits are settings, PostgreSQL and Redis limits are in Compose, and the frontend limit arrives
  with CP4; no automatic aggregate-capacity check exists yet.
- The boundary test checks imports only, not declared dependencies. mypy does not check the
  tests.
- The reference image is optional and will be provided before frontend visual work.
- The Filesystem connector was intermittent while CP1 and its corrections were written, so the
  work took several sessions. Only files confirmed by the connector are listed as written.

## CP2 implementation and verification

**Scope written.** CP2 adds the FastAPI app factory and startup settings validation, server-issued
request IDs, safe error envelopes, JSON logging, liveness/readiness checks, synchronous SQLAlchemy
engine and request-scoped sessions, an Alembic baseline, PostgreSQL and Redis Compose services,
and real-service integration tests. No auth/session/CSRF, Celery workers, backend image, frontend,
CI or scripts were added; those remain in their assigned phases/checkpoints.

| Area                                         | Implementation                                                                                | Owner evidence                                                                                                                                                                                             |
| -------------------------------------------- | --------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| App, errors, request IDs, logging and health | `backend/mccarthy_api/app.py`, `core/observability.py`, `core/health.py`                      | 12 targeted tests passed; Ruff passed.                                                                                                                                                                     |
| Database and Alembic                         | `core/database.py`, `backend/migrations/`                                                     | Ruff, formatting, mypy, 198 unit tests and `alembic heads` passed; one `0001_initial` head.                                                                                                                |
| Compose configuration                        | `compose.yaml`, `.env.example`                                                                | `docker compose config --quiet` passed; services listed as `postgres` and `redis`; default test suite: 201 passed, 2 deselected.                                                                           |
| Live services                                | `backend/tests/integration/test_services.py`                                                  | Both containers reported healthy; PostgreSQL baseline and `alembic check` passed; Redis AOF, 192 MiB maxmemory, `noeviction` and temporary-key round trip passed. Integration tests: 2 passed in 393.59 s. |
| Final repository-wide checks                 | Ruff, formatting, mypy, pytest, lock check, Compose config, Alembic heads, `git diff --check` | All passed in the owner's final run: 36 files formatted; 201 default tests passed, 2 integration tests deselected; 69 packages resolved; one `0001_initial` head; `git diff --check` clean.                |

The integration test run took 393.59 seconds as reported by pytest. No timing breakdown was
captured, so the cause is not established. The tests are explicitly marked `integration`; normal
`pytest` excludes them, while `pytest -m integration` runs them against the local services.

## CP3 implementation and verification

**Scope written.** CP3 adds a shared Python 3.12 Linux backend image, a Celery application with
separate `ingest` and `training` queues, one smoke task per queue, and the Compose services
`migrate`, `api`, `worker-ingest` and `worker-train`. The API and both workers use the same image;
the workers consume only their assigned queue. A named `storage_data` volume is shared by the API
and workers so files written by the API are visible to either worker. PostgreSQL and Redis
persistence and configuration from CP2 are retained. No accepted ADR was changed.

| Area                 | Implementation                                                                                                                                                                                          | Evidence state                                                                                                                    |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Backend image        | `backend/Dockerfile`, `.dockerignore`; Python 3.12 slim runtime, pinned uv build tool, non-root runtime user, installed workspace packages and Alembic files                                            | `docker compose build` passed                                                                                                     |
| Celery configuration | `backend/mccarthy_api/celery_app.py`; Redis broker, no result backend, explicit queues/routes, late acknowledgement, worker-lost rejection, prefetch 1, hard time limit and visibility timeout above it | unit suite passed; both live workers started with their own queue, exchange and routing key                                       |
| Queue smoke tasks    | `backend/mccarthy_api/tasks/smoke.py`; short-lived Redis acknowledgements without enabling Celery result storage                                                                                        | integration test passed: both workers consumed their routed smoke task                                                            |
| Compose stack        | `compose.yaml`; migration gate, API, dedicated workers, health checks, internal service URLs, shared storage and ADR-0009 memory limits                                                                 | build and `docker compose up -d` passed; migration exited successfully; API, PostgreSQL, Redis and both workers reported healthy  |
| Tests                | `backend/tests/unit/test_celery.py`, `backend/tests/integration/test_celery_workers.py`                                                                                                                 | default suite: 202 passed, 3 deselected; integration suite: 3 passed in 415.75 s                                                  |
| Runtime readiness    | `backend/mccarthy_api/core/health.py`                                                                                                                                                                   | fixed psycopg DSN conversion; `/health/live` and `/health/ready` both returned success, with ready reporting `{"status":"ready"}` |
| Documentation        | `README.md`, this section                                                                                                                                                                               | updated after verification; final diff and configuration checks recorded below                                                    |

**Owner verification commands.** Run from `C:\Dev\mccarthy-ai` in PowerShell. The first group
checks the source without changing Docker services:

```powershell
function Run { param([string]$c) Write-Host "`n> $c"; Invoke-Expression $c; Write-Host "exit=$LASTEXITCODE" }
Run "uv run ruff check ."
Run "uv run ruff format --check ."
Run "uv run mypy"
Run "uv run pytest -q"
Run "uv lock --check"
Run "git diff --check"
Run "docker compose config --quiet"
```

If those pass, build and start the full stack. This keeps the existing named PostgreSQL and Redis
volumes; do not use `docker compose down -v`:

```powershell
Run "docker compose build"
Run "docker compose up -d"
Run "docker compose ps"
Run "docker compose logs --no-color migrate api worker-ingest worker-train"
Run "curl.exe --fail --silent --show-error http://127.0.0.1:8000/health/live"
Run "curl.exe --fail --silent --show-error http://127.0.0.1:8000/health/ready"
Run "uv run pytest -q backend/tests/integration -m integration"
```

The integration suite checks PostgreSQL/Alembic and Redis as before, then confirms that both
workers advertise only their assigned queues and execute one routed smoke task each. The smoke
acknowledgements expire automatically after 60 seconds; the test also deletes its own keys.

**Verification run (2026-12-14).** The first image build and startup attempt exposed two runtime
configuration defects after the GHCR connection recovered: Celery was given queue-name strings
instead of Kombu `Queue` objects, and the training queue inherited the ingest exchange/routing key.
The API readiness check also passed a SQLAlchemy `postgresql+psycopg://` URL directly to
`psycopg.connect`, which requires a `postgresql://` DSN. These defects were corrected: both queues
now have explicit queue, exchange and routing-key definitions, and the readiness check converts
the driver-qualified URL before connecting.

After those fixes, Ruff lint passed, Ruff format reported 41 files already formatted, mypy passed
for 11 source files, and the default test suite passed (202 passed, 3 deselected). The Docker image
built; Compose started the stack; the migration service exited successfully; PostgreSQL, Redis,
the API and both workers reported healthy. Worker logs showed `ingest` bound to the ingest exchange
and `training` bound to the training exchange. `/health/live` returned `{"status":"live"}` and
`/health/ready` returned `{"status":"ready"}`. The integration suite passed all 3 tests in
415.75 seconds, including live worker queue inspection and execution of both routed smoke tasks.
CP3 was approved by the owner on 2026-12-14 and is marked complete.

## CP4 implementation and verification

**Scope implemented.** CP4 adds the Vite/React single-page frontend in `frontend/`, with Node 24,
React 19, Vite 8, TypeScript 5.9, Tailwind 4 and shadcn/ui (Radix primitives). Navigation uses
React Router 8 Data Mode; TanStack Query owns server-state fetching and polling. Recharts and
Plotly are installed for later chart features; Plotly is not loaded into the initial application
bundle. The generated API contract uses `openapi-typescript` and `openapi-fetch`.

**Implementation.**

| Area              | Implementation                                                                                                                                                                      | Evidence                                                                     |
| ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| Application shell | Responsive sidebar/mobile navigation, overview dashboard, route placeholders for datasets, experiments, models, deployments and settings, theme provider, favicon and page metadata | Vite production build and Playwright navigation test passed                  |
| API client        | `scripts/openapi-types.mjs` exports the FastAPI app-factory OpenAPI document, generates `frontend/src/lib/api/schema.d.ts`, and supports a non-mutating `--check` drift mode        | `npm run api:types:check` passed                                             |
| Health schema     | `HealthResponse` model gives the liveness/readiness success responses explicit `status: "live"                                                                                      | "ready"` types                                                               | Backend OpenAPI unit test and schema generation passed |
| Data fetching     | Shared TanStack Query client, typed `openapi-fetch` API client, readiness indicator with 30-second polling                                                                          | Frontend unit tests passed                                                   |
| UI foundation     | Tailwind 4, shadcn/ui Radix components, Geist variable font and Lucide icons                                                                                                        | Production build passed                                                      |
| Test foundation   | Vitest, Testing Library, MSW, Playwright Chromium and browser smoke test                                                                                                            | 2 frontend unit tests and 1 browser test passed                              |
| Dependencies      | Exact frontend versions pinned in `package.json` and `package-lock.json`; jsdom 29.1 selected for Node 24.12 compatibility; generated Vite assets removed/ignored                   | `npm install` passed; production dependency audit reported 0 vulnerabilities |

**Verification run (2026-12-15).** In `frontend/`, `npm run typecheck`, `npm run lint`, `npm test`
(2 passed), `npm run api:types:check`, `npm run build`, `npm run format:check` and
`npm audit --omit=dev` all passed. The production build transformed 2,368 modules and emitted a
402.51 kB JavaScript entry bundle (129.02 kB gzip) plus 34.87 kB CSS (7.04 kB gzip). Plotly is
not imported by the initial routes and therefore is not in that entry bundle. `npm run test:e2e`
passed its Chromium test: the overview loaded and navigation to Datasets worked.

Backend regression checks after the health-schema change also passed: `uv run pytest -q
backend/tests/unit/test_app.py` (4 passed), targeted Ruff (`All checks passed!`) and `uv run mypy`
(`Success: no issues found in 11 source files`).

**Runtime verification.** During the automated browser-test run the Docker Desktop Linux engine
was unavailable, so Vite logged an API-proxy connection refusal while the navigation test ran.
After that run, the owner confirmed that the frontend is working with the running stack
(`reported`; raw runtime output was not provided). No Docker services or volumes were stopped,
removed or modified by this checkpoint.

CP4 is implemented, its available automated checks passed, and the owner approved it on 2026-12-15.

## Architectural decisions

ADR-0001 to ADR-0014 are in `docs/adr/README.md`, all Accepted. Accepted does not mean
implemented. CP1 puts these into practice: ADR-0004 (the pickle-family import ban), ADR-0009
(settings and limits), ADR-0011 (this file and its evidence states), ADR-0012 (toolchain) and
ADR-0013 (workspace and package boundaries). CP2 additionally implements the app, synchronous
database/session and Alembic portions of ADR-0012/0013, and the Redis AOF/noeviction decision in
ADR-0003/0009. No accepted ADR was changed in CP2.

## Testing results

- Baseline: the owner's results are in the section above (`reported`, output not shown).
- Corrections: the owner ran the commands below in PowerShell on Windows (Python 3.12.2) and
  pasted the output. The date is the day the output was shown to the assistant, 2026-12-04:
  the output itself carries no date.

| Command                          | Exit | Output as shown                                                                       | State                                                     |
| -------------------------------- | ---- | ------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| `uv sync --all-packages`         | 0    | Resolved 69 packages; rebuilt and reinstalled `mccarthy-backend` 0.1.0                | verified                                                  |
| `uv run python --version`        | 0    | Python 3.12.2                                                                         | verified                                                  |
| `uv run ruff check .`            | 0    | All checks passed!                                                                    | verified                                                  |
| `uv run ruff format --check .`   | 0    | 24 files already formatted                                                            | verified                                                  |
| `uv run mypy`                    | 0    | Success: no issues found in 4 source files                                            | verified                                                  |
| `uv run pytest -q`               | 0    | 183 passed in 2.00s                                                                   | verified                                                  |
| `uv lock --check`                | 0    | Resolved 69 packages                                                                  | verified                                                  |
| `git check-ignore -v .env .venv` | 0    | `.gitignore:21:.env` and `.gitignore:5:.venv/`                                        | verified                                                  |
| `git status --short -uall`       | 0    | 10 modified files, 2 untracked `__init__.py` files and the stray file; nothing staged | failed: the pass criterion was not met (see Known issues) |

The count of 24 files is higher than the 7 Python files. It equals 7 Python files plus 17
Markdown files, so the Ruff version in use appears to check Markdown too. A sandbox test with
Ruff 0.17.6 agrees (see the pre-flight section), but the owner's output does not list the files.

Owner's follow-up report, made after the run of 2026-12-04 and before the decisions of
2026-12-05 (`reported`, no output shown):

- `git diff --check` passes.
- The working tree has 10 modified tracked files and 2 untracked `__init__.py` files, and the
  stray file has been removed.
- A search of the Python source found `SECRET_KEY` and `API_KEY_PEPPER` defined and validated in
  `settings.py`, no CSRF HMAC or API-key HMAC implementation, and none of the three error
  codes. That matches the design, because those decisions are implemented in Phases 2 and 7.

The assistant's grep of the on-disk `settings.py`, `test_settings.py` and `.env.example` agrees.
The only mentions of CSRF and HMAC are comments in `settings.py` (lines 65 to 68) and in
`.env.example`, and `test_settings.py` mentions neither CSRF nor any of the three error codes.

The commit, the staging, the push, the clean tree and the checks after the documentation round
are verified from the terminal output of 2026-12-06, supplied and reviewed in the ChatGPT
project review: see CP1 completion for the list and the sources.

Facts provided by the owner

| Fact                                               | Value                                                        | State                                                                       |
| -------------------------------------------------- | ------------------------------------------------------------ | --------------------------------------------------------------------------- |
| Docker VM capacity (raised by the owner after CP0) | `CPUs=8 Memory=10429353984 bytes` (about 9,946 MiB, 9.7 GiB) | reported: the output was given by the owner, the command line was not shown |

## Sandbox pre-flight (not verification)

These results come from the assistant's own Linux sandbox. They do not count as verification of
the repository: only the owner's PowerShell run does. They are kept so that a failure on the
owner's machine can be compared with them.

- CP1 files, before they were written to the repository (Python 3.12.3): 158 tests passed.
- Corrections, before they were written to the repository (Python 3.12.3): `uv sync` worked,
  `ruff check` and `ruff format --check` were clean, `mypy` was clean (4 source files) and 183
  tests passed. The owner should see 183 tests locally.
- Files as they are on disk after the corrections, copied to a scratch directory (Python
  3.12.3, with pydantic 2.14.4, pydantic-settings 2.16.4 and pytest 9.2.0 installed by pip, not
  the locked versions): `.env.example` has 45 keys and `Settings` has 45 fields with the same
  names, every default matches, and the required fields are `app_env`, `database_url` and
  `redis_url`. `test_settings.py` alone: 171 passed. The other two test files hold 9 tests
  (banned imports) and 3 tests (boundary), counted from the files, which gives the expected 183. Only `settings.py`, `.env.example` and `test_settings.py` were copied. Ruff and mypy
  were not rerun on the current files.
- The owner's run of 2026-12-04 matched the pre-flight: 183 tests passed and mypy checked 4
  source files.
- Documentation round of 2026-12-05, on copies of the four changed documents (`PROGRESS.md`,
  `docs/adr/README.md`, ADR-0001 and ADR-0002): no trailing whitespace, tabs, carriage returns
  or blank line at the end of a file, which is what `git diff --check` looks for, and every
  table in `PROGRESS.md` has the same column count in every row. A test directory with one
  Python file and one Markdown file holding an unformatted Python block showed that Ruff 0.17.6
  counts and checks Markdown files. The four documents plus one Python file reported "5 files
  already formatted". This is not a run in the repository, and the repository's Ruff
  configuration was not applied.

## Design evidence (not verification)

Measured in the same sandbox while designing. The repository's own tests must re-check each
item.

- skops: 497 pipelines across all 14 algorithms, 494 round-tripped with identical predictions,
  3 scikit-learn fit errors (liblinear on multiclass) and no serialization failures. 110
  sparse-trained pipelines also round-tripped (ADR-0004).
- Sparse input: 110 of 122 option and dataset combinations were accepted and 12 raised errors
  (ADR-0005).
- Memory estimate: exact for one-hot output and an upper bound with rare-category grouping
  (ADR-0009).
- Excel: python-calamine took 1.2 s against 5.9 s for openpyxl on a one-million-cell workbook
  (ADR-0003).
- CSV: default type inference turns `01234` into 1234 (ADR-0003).

## Verification commands for the corrections (run on 2026-12-04)

Run from `C:\Dev\mccarthy-ai` in PowerShell. Paste the output; do not save it inside the
project.

```powershell
function Run { param([string]$c) Write-Host "`n> $c"; Invoke-Expression $c; Write-Host "exit=$LASTEXITCODE" }
Run "uv sync --all-packages"
Run "uv run python --version"
Run "uv run ruff check ."
Run "uv run ruff format --check ."
Run "uv run mypy"
Run "uv run pytest -q"
Run "uv lock --check"
Run "git check-ignore -v .env .venv"
Run "git status --short -uall"
```

Pass criteria

- Every command exits 0.
- `uv run python --version` reports Python 3.12.
- Ruff, Ruff format and mypy report no problems.
- pytest passes with 183 tests.
- `uv lock --check` passes.
- `git check-ignore -v` names a `.gitignore` rule for each of `.env` and `.venv`.
- `git status` shows the old `backend/app` files as deleted, `backend/mccarthy_api/` as new,
  and no stray file. This criterion assumed that the rename was still uncommitted. It was not
  met on 2026-12-04: the removal and most of the new files were already committed, and the
  stray file was still present (see Known issues).

## Commands to re-run after the documentation round of 2026-12-05

Only Markdown files changed in this round (`PROGRESS.md`, `docs/adr/README.md`, ADR-0001 and
ADR-0002), so these are the commands whose result can change. `uv sync`, pytest, mypy and
`uv lock --check` cover no Markdown and were not rerun, so their evidence is still the owner's
run of 2026-12-04. `uv run ruff format --check .`, `uv run ruff check .` and `git diff --check`
were run afterwards and passed: verified from the terminal output of 2026-12-06 (ChatGPT
project review). Before the commit, `git diff --stat` showed
`11 files changed, 451 insertions(+), 102 deletions(-)`: verified from the output supplied in
the same review. The empty `git status --short -uall` after the commit is verified from it as
well (see CP1 completion).

```powershell
function Run { param([string]$c) Write-Host "`n> $c"; Invoke-Expression $c; Write-Host "exit=$LASTEXITCODE" }
Run "uv run ruff format --check ."
Run "uv run ruff check ."
Run "git diff --check"
Run "git status --short -uall"
Run "git diff --stat"
```

Expected

- Both Ruff commands exit 0, and the format check still reports 24 files, because no file was
  added.
- `git diff --check` prints nothing and exits 0.
- `git status` shows 11 modified tracked files (the 10 of the previous round plus
  `docs/adr/README.md`), the 2 untracked `__init__.py` files, nothing staged and no stray file.
- `git diff --stat` lists only those modified files.

## Phase 4 — P4-CP5 and P4-CP6 status (2026-12-23)

P4-CP4 was approved and pushed in four commits, ending at `96079bb` on `origin/main`.
The local and remote `main` branches were fetched and verified equal before P4-CP5 began.

P4-CP5 was owner-approved and pushed in four commits: `ca09dc1`, `5111ffc`, `ccdbd30`, and
`ef555a0`. It adds a framework-independent
preprocessing preview in `ml_engine`, an authenticated owner-scoped Parquet preview endpoint,
and the wizard's sixth step for transformed-data inspection and memory estimation. Imputers and
encoders fit on training rows only and are reused for validation/test. The preview does not save
an experiment, fit a model estimator, or enqueue training.

Preprocessing components are fitted one feature at a time; the API never materializes the full
transformed training matrix just to produce the sample. The displayed training sample is bounded,
and held-out partitions are transformed in 256-row batches. The source projection is guarded
against the API container's 80% memory headroom before conversion to pandas. Random seeds are
validated against scikit-learn's supported range, including the additional seed used by a
validation split.

CP5 verification on 2026-12-23: the full Python suite passed (360 passed, 21 deselected), Ruff and
mypy passed (32 source files), frontend TypeScript/ESLint/OpenAPI/Prettier checks passed, all 46
frontend tests passed, and the production build passed. Vite emitted its non-blocking bundle
size advisory. Playwright, Docker Compose runtime checks and hosted CI were not run for CP5 and
were addressed by the CP6 integration gate.

P4-CP6 implementation adds `backend/tests/integration/test_experiment_preview_api.py`, an isolated
PostgreSQL/Redis-backed API test that writes and reads a real immutable Parquet snapshot. It verifies
successful preview preparation and cleaning counts, authenticated owner isolation, anonymous
rejection, non-ready version rejection, invalid target/task rejection, `Cache-Control: no-store`,
and that no experiment or training state is persisted. The `@live` Chromium flow now uploads a
60-row CSV, waits for the real ingestion worker, explores the ready dataset, and completes all six
wizard steps through the live preprocessing-preview endpoint. It checks the returned split/fit
metadata, bounded training preview, and no-store response.

CP6 verification on 2026-12-23: the full default Python suite passed (360 passed, 22 deselected);
Ruff, mypy (32 source files), frontend TypeScript, ESLint, Prettier, OpenAPI consistency, all 46
frontend unit tests and the production build passed. The ordinary Playwright suite passed 9 tests.
The isolated live stack passed all 22 PostgreSQL/Redis/worker integration tests and the live Chromium
workflow (1 passed in 17.4 seconds). Alembic migration and API readiness passed. The exact temporary
Compose project, containers, network, volumes and runtime image were removed successfully. Hosted
GitHub Actions were not run. The existing non-blocking Vite bundle-size advisory remains. The owner
approved this evidence on 2026-12-24; Phase 4 is closed. CP6 was committed and pushed in
`018549b`, `d7089b3` and `c3a9c9e`. The pre-existing untracked `HANDOFF.md` has been left untouched.

## Phase 5 — P5-CP1 algorithm catalog and estimator construction (2026-12-24)

**Status:** owner-approved and pushed in `c53646a`; the Phase 5 plan and roadmap update was pushed
in `ef81672`, followed by the documentation-formatting CI update in `5b8d56b`.

### Delivered

- Added `ml_engine/src/mccarthy_ml/algorithms.py`, a framework-independent immutable catalog with
  seven classification and seven regression estimator entries (14 task-specific entries total).
- Each entry declares its stable ID, task, estimator class, parameter defaults, parameter types,
  choices and numeric bounds. The builder only resolves classes listed in the code-owned catalog.
- Added typed validation for task mismatches, unknown algorithms/parameters, incorrect types,
  non-finite or out-of-range numbers, invalid matrix formats and unsupported dense/sparse options.
- Enforced the accepted ADR-0005 sparse restrictions for KNN, Linear Regression and Ridge. The
  constructor injects the random seed and supported `n_jobs` only from trusted runtime arguments;
  callers cannot override those through model parameters.
- XGBoost classification/regression entries are optional and lazily detected. XGBoost is not
  installed in this environment, so both entries report unavailable with an install instruction;
  no substitute estimator is selected. Data-dependent loss options that require target-value
  guards (binary-only exponential boosting and Poisson regression criteria) are not advertised.
- Added `ml_engine/tests/test_algorithms.py`. No backend API, migration, job persistence, Celery task,
  training workflow, artifact serializer, frontend code or dependency/lockfile change was added.

### Verification evidence

- Targeted tests: `33 passed`; all 12 installed estimators fitted and predicted using dense and
  sparse matrices. The two optional XGBoost estimators were detected as unavailable.
- Ruff format/check passed; mypy passed for the new module.
- `scripts/verify.ps1 -SkipE2E` passed: Python suite `393 passed, 22 deselected`; Ruff format/check;
  mypy (33 source files); frontend Prettier, ESLint, TypeScript, OpenAPI consistency, 46 Vitest tests;
  production build; Compose configuration; and `git diff --check`.
- Ordinary Playwright suite: `9 passed, 1 skipped`. The skipped `@live` case requires the isolated
  real-service stack and was not run for this ML-only checkpoint.
- The production build retains the existing non-blocking Vite bundle-size advisory (545.77 kB JS,
  161.69 kB gzip). Hosted GitHub Actions were not run.

## Phase 5 — P5-CP2 framework-independent training and evaluation (2026-12-24)

**Status:** owner-approved and pushed on 2026-12-24. Implementation commit: `c468f4d`;
checkpoint documentation commit: `43f6108`.

### Delivered

- Refactored `ml_engine/src/mccarthy_ml/experiment_preview.py` to expose shared, internal helpers
  for dataset-level cleanup, deterministic train/validation/test splitting, and per-feature
  imputer/encoder construction. The preview and training paths now use the same preparation
  implementation and the same feature transformation factory.
- Added `ml_engine/src/mccarthy_ml/training.py` with `run_training_evaluation`, a framework-independent
  fit/evaluate entry point. It reuses the Phase 4 preparation gate for validation, split feasibility,
  category/feature limits, matrix selection and memory estimates.
- Fits preprocessing and the selected catalog estimator on training rows only. The returned fitted
  scikit-learn `Pipeline` retains the preprocessing and estimator together for the CP3 artifact
  boundary. Dense and CSR sparse output are preserved for later prediction.
- Evaluates train, validation and test partitions with bounded prediction batches. Classification
  reports accuracy, macro precision/recall/F1, confusion matrices, binary ROC-AUC and supported
  curves; multiclass probability-based OVR AUC is emitted only when genuine class probabilities
  are available. Regression reports MAE, MSE, RMSE and R², plus bounded test-only diagnostic curves.
- Metric and curve data is finite and bounded. `TrainingResult.as_dict()` returns JSON-friendly
  evaluation data without serializing or exposing the fitted pipeline object.
- Added `ml_engine/tests/test_training.py`, including a fit/evaluate smoke matrix for every installed
  catalog estimator in both dense and sparse formats. No API route, migration, persisted job, Celery
  task, worker lifecycle, artifact serializer or frontend workflow was added.

### Verification evidence

- Targeted Phase 4 preview and Phase 5 training tests: `36 passed`.
- All 12 installed catalog estimators trained and evaluated in both dense and sparse modes. The two
  XGBoost entries were unavailable because the optional package is not installed.
- Ruff format/check passed; mypy passed for both ML-engine source modules.
- `scripts/verify.ps1 -SkipE2E` passed: Python suite `409 passed, 22 deselected`; Ruff format/check;
  mypy (34 source files); frontend Prettier, ESLint, TypeScript, OpenAPI consistency, 46 Vitest tests;
  production build; Compose configuration; and `git diff --check`.
- Ordinary Playwright suite: `9 passed, 1 skipped`. The skipped `@live` case requires the isolated
  real-service stack and was not run for this ML-only checkpoint.
- The production build retains the existing non-blocking Vite bundle-size advisory (545.77 kB JS,
  161.69 kB gzip). Hosted GitHub Actions were not run. No dependency or lockfile changes were made.

## Phase 5 — P5-CP3 safe model artifacts and compatibility gate (2026-12-25)

**Status:** owner-approved and pushed. Implementation commit `fd7d018` and checkpoint documentation
commit `8acf563` are on `main`.

### Delivered

- Added `ml_engine/src/mccarthy_ml/artifacts.py` with skops-only artifact persistence and no unsafe
  serializer fallback. The module stays independent of FastAPI, SQLAlchemy, Celery and Redis.
- Added a fixed code-owned trust allowlist. Save inspects untrusted types, rejects anything outside
  the allowlist, reloads the temporary artifact with the fixed trust list and verifies identical
  predictions before atomically publishing the artifact.
- Added fitted-pipeline structural checks against the algorithm catalog and Phase 4 preprocessing
  contract, including the sparse conversion step and exact estimator class.
- Added a JSON sidecar manifest with format/schema, algorithm/task, matrix format, transformed feature
  names, file size, SHA-256, NumPy/SciPy/scikit-learn/skops/XGBoost versions, observed untrusted types
  and pipeline step names. Manifest writes use a temporary file and atomic replacement.
- Added load-time manifest schema/type checks, exact library-version compatibility, digest and size
  checks, trust-boundary checks, estimator/structure validation and transformed-feature validation.
- Added `ml_engine/tests/test_artifacts.py` with save/load, dense/sparse round trips, digest and
  manifest tampering, library mismatch, algorithm mismatch, and catalog/preprocessing compatibility
  coverage.
- The current production preprocessing API does not expose grouped one-hot encoding or scalers.
  Those combinations are explicitly not claimed as supported; the CP3 gate covers the actual
  Phase 4 options and documents the additional ADR-0004 matrix work required before offering them.

### Verification evidence

- Targeted artifact tests: `59 passed` (including all 12 installed estimators round-tripped in dense
  and sparse formats; the two optional XGBoost estimators are unavailable in this environment).
- The preprocessing compatibility grid covers four numeric missing-value strategies, three
  categorical missing-value strategies, one-hot and ordinal encoding, and dense/sparse behavior.
  All supported combinations round-trip; sparse ordinal combinations are rejected by the existing
  Phase 4 contract.
- Ruff check/format and mypy for the artifact module passed.
- `scripts/verify.ps1 -SkipE2E` passed: `468 passed, 22 deselected`; Ruff format/check; mypy (35
  source files); frontend Prettier, ESLint, TypeScript, OpenAPI consistency, 46 Vitest tests;
  production build; Compose configuration; and `git diff --check`.
- Ordinary Playwright suite: `9 passed, 1 skipped`. The skipped `@live` flow requires the isolated
  real-service stack and was not run for this ML-engine checkpoint.
- The production build retains the existing non-blocking Vite chunk-size advisory (545.77 kB JS,
  161.69 kB gzip). Hosted GitHub Actions were not run. No dependency or lockfile changes were made.

## Phase 5 - P5-CP4 durable training jobs and admission API (2026-12-25)

**Status:** owner-approved and pushed. Implementation commit `d1c37ec`; checkpoint documentation
commit `2376317` is on `main`.

### Delivered

- Added migration `backend/migrations/versions/0005_training_jobs.py` and the SQLAlchemy
  `TrainingJob` model. A job stores its owner and dataset-version references, queued/running/terminal
  state, attempt and dispatch timestamps, algorithm and effective parameter snapshot, experiment
  configuration snapshot, selected matrix format, memory estimate/budget, and training dimensions.
- Added `POST /datasets/{dataset_id}/versions/{version_id}/training-jobs` with a 202 response.
  Submission reuses the existing Phase 4 ready-snapshot and preprocessing preview gate, validates
  algorithm/task/parameters/matrix compatibility against the catalog, expands catalog defaults,
  checks the configured memory budget, and stores an owner-scoped durable job record.
- Queue admission serializes same-owner requests with a PostgreSQL user-row lock and all training
  submissions with a dedicated PostgreSQL advisory transaction lock. The transaction enforces both
  `MAX_QUEUED_JOBS_PER_USER` and `MAX_QUEUED_TRAINING_JOBS` before committing the queued record.
- The job row is the transactional PostgreSQL enqueue/outbox record. CP5 registers the corresponding
  worker task and the durable publisher; the dispatcher runs on the ingestion queue and publishes
  the registered execution task to the isolated training queue.
- Extended dataset deletion impact and confirmation to include queued/running training jobs and to
  lock those job rows before dataset versions. A queued training job now blocks deletion of its
  source snapshot.
- Added unit tests for schema constraints, migration ancestry, OpenAPI exposure, effective
  parameters, task mismatch and queue limits. Added real PostgreSQL/Redis integration tests for
  owner isolation, durable persistence, global/per-user caps and deletion blocking.

### Verification evidence

- Full Python unit suite: `474 passed, 24 deselected`.
- Ruff: 98 Python files already formatted; full lint passed.
- Strict mypy: no issues in 35 source files.
- Offline Alembic SQL generation completed through `0005_training_jobs`.
- `scripts/verify.ps1 -SkipE2E` passed: Python tests, Ruff, mypy, frontend Prettier/ESLint/
  TypeScript, generated OpenAPI type consistency, 46 Vitest tests, production build, Compose
  configuration validation and `git diff --check`.
- The new CP4 PostgreSQL/Redis integration tests were written but not run at this checkpoint: Docker
  Desktop and local PostgreSQL/Redis services were unavailable.
- Playwright and hosted GitHub Actions have not been run for CP4. The production build retains the
  existing non-blocking Vite bundle-size advisory (545.77 kB JS, 161.69 kB gzip).
- No dependency or lockfile changes were made.

### Dispatch boundary

CP4 commits the durable queue entry in the same PostgreSQL transaction as its complete validated
configuration and resource admission. CP5 adds the registered Celery task, dispatcher, atomic worker
claim and recovery lifecycle without changing PostgreSQL's role as the source of truth.

## Phase 5 - P5-CP5 training worker lifecycle and monitoring API (2026-12-26)

**Status:** implemented, real-service verified, owner-approved and pushed.

### Delivered

- Added migration `0006_training_lifecycle` with worker stages, an idempotent cancellation request,
  bounded JSON result storage, verified artifact metadata, and append-only `training_job_logs` with a
  monotonic database cursor. The storage-deletion journal now supports training-job artifact sources.
- Registered the training execution and dispatch tasks with Celery. Beat dispatches from the
  `ingest` queue, reserves due PostgreSQL outbox rows before publishing, and sends work to the
  dedicated `training` queue. The existing isolated Compose training worker is reused.
- Added an atomic queued-job claim bound to the current Celery delivery, per-owner running-job
  admission, a separate heartbeat thread for long estimator fits, worker-side source/configuration/
  memory revalidation, and bounded prediction checkpoints for cancellation.
- Added bounded exponential retries for transient failures, stale-lease recovery after worker loss,
  duplicate-delivery protection, explicit terminal failures after the attempt limit, and soft/hard
  Celery time limits. A stale or superseded delivery cannot publish a result for a newer lease.
- Connected the worker to the framework-independent fit/evaluate pipeline and the CP3 skops-only
  artifact module. Successful completion stores finite evaluation results and a verified artifact
  reference atomically, after rechecking the owner's storage quota.
- Added owner-scoped `GET /training-jobs/{job_id}`, cursor-paged
  `GET /training-jobs/{job_id}/logs`, and idempotent `POST /training-jobs/{job_id}/cancel`. Queued
  cancellation is immediate; running cancellation is honored at safe worker boundaries and does not
  forcibly interrupt an estimator's fit call.
- Extended dataset deletion impact and the deletion journal to include both model artifacts and
  manifests. Orphan reconciliation protects referenced artifacts and scans the artifact namespace;
  the deletion review UI now labels model artifacts separately from Parquet snapshots.
- Added ML callback tests, monitoring/cancellation unit tests, migration/model/settings/Celery tests,
  storage reconciliation tests, OpenAPI coverage, and a real PostgreSQL/Redis worker integration
  scenario for stale recovery, duplicate delivery, model fit, artifact save/load verification,
  status/log polling, retry backoff, queued/running cancellation, attempt exhaustion, and artifact
  deletion.

### Verification evidence

- Full Python suite: `501 passed, 25 deselected`.
- Full Ruff lint passed; Python formatting check passed for 103 files; strict mypy passed across 37
  source files.
- Offline Alembic SQL generation passed through `0006_training_lifecycle`.
- `scripts/verify.ps1 -SkipE2E` passed all requested checks: locked Python workspace and lockfile,
  Ruff, mypy, Python tests, frontend Prettier/ESLint/TypeScript, generated OpenAPI type consistency,
  46 Vitest tests, production build, Docker Compose configuration, and tracked-diff whitespace.
- A frontend regression assertion verifies model-artifact and manifest deletion-impact rendering.
- The isolated Compose stack built and started successfully; PostgreSQL and Redis became healthy,
  Alembic migrated through `0006_training_lifecycle`, and the API plus both dedicated workers became
  healthy.
- The complete service-backed integration suite passed: `25 passed`, including real API upload and
  ingestion, stale training-lease recovery, duplicate Celery delivery, model fitting, skops artifact
  publication, owner-visible status/log polling, retry scheduling, queued/running cancellation,
  exhausted-attempt recovery, and worker-backed artifact/source-file deletion.
- Live Chromium authentication, dataset upload and experiment-preparation flow passed: `1 passed`
  (`@live`) against the same isolated Compose API and workers.
- Hosted GitHub Actions were not run. The production build retains the non-blocking Vite bundle-size
  advisory (545.83 kB JS, 161.72 kB gzip).
- No dependency or lockfile changes were made.

### Operational boundary

Job state and logs remain in PostgreSQL; Redis transports at-least-once Celery messages and no Celery
result backend is introduced. A fit call cannot be safely interrupted mid-estimator; cancellation is
recorded immediately and applied as soon as the worker reaches the next stage or evaluation batch
checkpoint. Worker-loss recovery relies on the persisted heartbeat lease and bounded attempt count.

**Owner approval:** approved and pushed. Training implementation commit `450c579`; checkpoint and
roadmap documentation commit `e17376a`.

## Phase 5 - P5-CP6 frontend workflow and Phase 5 integration exit (2026-12-26; closed 2026-12-27)

**Status:** owner-approved, individually committed and pushed; Phase 5 is formally closed.

### Delivered so far

- Added authenticated `GET /training-jobs/algorithms` to expose catalog-owned estimator metadata:
  task type, optional dependency availability, defaults, supported parameter ranges/choices, and
  dense/sparse compatibility restrictions.
- Added owner-scoped `GET /training-jobs` with bounded pagination, newest-first receipts, artifact
  availability/size, and `Cache-Control: private, no-store`.
- Regenerated `frontend/src/lib/api/schema.d.ts` from the FastAPI OpenAPI document; added typed
  browser API functions for catalog retrieval, training submission, job list/detail, logs and cancel.
- Extended the seven-step experiment wizard from preprocessing preview to algorithm selection and
  catalog-defined parameter controls. Training submission reuses the reviewed dataset version and
  preprocessing configuration; backend validation and admission remain authoritative.
- Replaced the Experiments placeholder with the user's recent training-run list and links to reopen
  individual runs.
- Added a run-detail page with queued/running polling, worker-stage and log display, safe cancellation,
  evaluation metrics by partition, classification confusion matrix, supported bounded test curves,
  and private artifact status. Polling stops once a job is terminal. No model registration or
  artifact-download behavior is introduced ahead of Phase 6.
- Preserved nullable numeric estimator defaults such as Decision Tree `max_depth: null` as true
  `null` submissions. The live Chromium scenario selects Decision Tree, trains with the unset depth,
  verifies the ROC chart, then continues into dataset and artifact deletion.

### Verification completed so far

- Backend router tests: `8 passed`; full Python suite: `503 passed, 25 deselected`.
- Full frontend Vitest suite: `49 passed` across 9 files, including async result-curve loading.
- Full `scripts/verify.ps1 -SkipE2E` passed: Ruff, strict mypy (37 source files), Python tests,
  TypeScript, ESLint, Prettier, OpenAPI consistency, frontend tests, production build, Compose config
  and diff whitespace checks.
- Isolated PostgreSQL/Redis/worker suite: `25 passed`. The training-worker integration test checks all
  14 catalog entries, response cache policy, owner-scoped run history, a foreign user's empty list and
  404 on another owner's job, real training/evaluation, artifact publication and deletion cleanup.
- Live Chromium: `1 passed` in 27.6 seconds against the real API, PostgreSQL, Redis and workers. The
  flow covers registration/login, ingestion, preprocessing, catalog selection, training submission,
  model evaluation, nullable Decision Tree depth, ROC chart loading, verified artifact publication,
  confirmed dataset/artifact deletion and account security. Its test timeout is 240 seconds.
- Production bundle: main JavaScript 575.69 kB (168.48 kB gzip); evaluation charts are a lazy-loaded
  433.12 kB chunk (121.69 kB gzip), requested only when persisted curves exist. The existing
  non-blocking Vite main-chunk warning remains.
- Hosted GitHub Actions push run #68 passed all three jobs: Backend quality, Frontend quality and
  Compose integration. The run was triggered by the final CP6 push at `b5bc132`.
- All 21 CP6 files were individually committed and pushed to `main`; each CP6 commit contains exactly
  one file. The final CP6 commit is `b5bc132` (`feat(training): render lazy-loaded evaluation charts`).
- The isolated stack's exact-name cleanup removed and verified all containers, volumes, network,
  image and temporary override. The normal development stack was not touched.

**Owner approval:** P5-CP6 was approved on 2026-12-27 after review of the implementation and
verification evidence. Phase 5 is complete and formally closed. The Phase 6 plan was approved on
2026-12-28; P6-CP1 is now in progress, with later checkpoints gated by owner review.

## Phase 6 — P6-CP1 experiment comparison contract and API (2026-12-28)

**Status:** owner-approved, individually committed and pushed. The Phase 6 plan was approved to start
P6-CP1 on 2026-12-28. All eight CP1 files were committed separately; final commit `3e2831f` is on
`main`. Hosted GitHub Actions run #96 passed all three jobs.

### Delivered locally

- Added authenticated `POST /training-jobs/compare`, accepting two to four distinct run IDs. The
  query scopes both `TrainingJob.owner_id` and the joined `Dataset.owner_id` to the authenticated
  user. Unknown and foreign IDs both return `404`.
- Only successful runs are eligible. Comparisons require the same immutable dataset version, task,
  target, train/validation/test percentages, random seed, stratification setting, duplicate-removal
  setting and exact set of pre-split `drop_rows` columns. Estimator, parameters, selected features,
  imputers, encoders and matrix format may differ and are returned as per-run experiment context.
- Added task-specific metric allowlists: classification (accuracy, macro precision/recall/F1 and
  available ROC-AUC variants) and regression (MAE, MSE, RMSE and available R²). Non-finite, unknown
  and task-inappropriate metrics are omitted; missing metrics are not represented as zero.
- The response identifies test as the primary partition and returns bounded partition row counts
  and metrics only. Curves, confusion matrices, sample-level data, filesystem paths and storage keys
  are not included. Responses use `Cache-Control: private, no-store`.
- Added comparison request/response schemas, stable errors for duplicates, incomplete runs,
  incompatible evaluation context and invalid results, and OpenAPI min/max selection bounds.
- Regenerated `frontend/src/lib/api/schema.d.ts`. No migration, new dependency, UI or browser flow
  was added in CP1.
- Added unit tests for two- and four-run comparisons, classification/regression metric filtering,
  finite values, response privacy, owner scoping, foreign/missing IDs, unsuccessful runs, all
  evaluation-context mismatch dimensions and missing test metrics. Extended the integration
  training-worker scenario to cover a real trained result, a second persisted run, authenticated
  comparison, anonymous rejection and cross-owner rejection.

### Verification evidence observed

- `scripts/verify.ps1 -SkipE2E` passed after the final code change: Python unit suite `521 passed,
25 deselected`; Ruff format/check; strict mypy with no issues in 37 source files; frontend
  Prettier, ESLint, TypeScript, generated OpenAPI consistency, `53` Vitest tests, production build,
  Docker Compose configuration validation and `git diff --check`.
- Focused comparison router and app/OpenAPI tests: `33 passed`. The full isolated service-backed
  integration suite passed: `25 passed in 48.55s`, including a real trained artifact result compared
  with a second persisted run, plus authenticated comparison, anonymous rejection and cross-owner
  rejection. PostgreSQL/Redis, API and both workers were healthy; Alembic migration completed.
- The production build retains the existing non-blocking Vite chunk advisory (main JS 595.88 kB,
  175.54 kB gzip; lazy evaluation-chart chunk 433.79 kB, 121.95 kB gzip).
- The stack-smoke script's ancillary live Chromium test initially timed out after 240 seconds at
  `frontend/e2e/auth-live.spec.ts:99` when the expanded sidebar intercepted a main-content click.
  The defect was corrected in CP2 by synchronizing the main content offset with the expanded
  sidebar width, and the ordinary Playwright workspace test now asserts the 256px offset.
- The isolated smoke-test project `mccarthy-stack-smoke-20261228-062054-808185c2` and its disposable
  containers, volumes, network, image and temporary Compose override were removed on explicit owner
  instruction and verified absent. The normal Compose project and its data were not touched.
- Hosted GitHub Actions push run #96 passed Backend quality, Frontend quality (including ordinary
  browser smoke) and Compose integration.
- No dependency or lockfile changes were made. Existing untracked `HANDOFF.md` was left untouched.

**Owner approval:** P6-CP1 was approved, committed and pushed as eight separate one-file commits.
The 25-test real-service PostgreSQL/Redis/worker integration suite passed, and hosted CI run #96
passed Backend quality, Frontend quality and Compose integration.

## Phase 6 — P6-CP2 experiment history and comparison UI (2026-12-28)

**Status:** implemented locally and verified; awaiting owner review. No CP2 files have been
committed or pushed. P6-CP1 remains approved, committed and pushed.

### Delivered locally

- Extended Experiments history with accessible selectors for completed runs. The UI allows two to
  four distinct successful runs, disables active/failed/cancelled jobs and blocks additional
  selections after the four-run limit. Keyboard selection/unselection is supported.
- Added a typed React Query integration for `POST /training-jobs/compare`. Server compatibility
  checks remain authoritative; API errors are shown on the history page without navigating away.
- Added the URL-addressable `/experiments/compare` route. It validates two to four distinct UUIDs,
  then displays shared dataset/task/target/split context, test metrics as the primary comparison,
  optional training and validation metrics separately, and estimator/configuration differences
  including parameters, feature preprocessing, encoding and matrix format.
- Classification and regression metric tables are task-specific. Missing values remain absent and
  render as unavailable rather than zero. A comparison with no train/validation partitions has an
  explicit empty state.
- Fixed the expanded sidebar's overlapping content by matching the main content offset to the
  sidebar's expanded width. Preserved existing training-run detail links, wizard setup reopening,
  polling, cancellation and evaluation charts.
- No backend contract, database migration, dependency or lockfile changes were required.

### Verification evidence

- Full frontend Vitest suite: `60 passed` across 11 files, covering classification/regression,
  missing metrics, loading/failure/empty states, selection limits, incompatible selection feedback
  and keyboard operation.
- TypeScript, ESLint, Prettier, generated OpenAPI type consistency and production build passed. The
  Vite non-blocking chunk-size advisory remains (main JavaScript 611.49 kB, 178.80 kB gzip; lazy
  evaluation-chart chunk 433.79 kB, 121.95 kB gzip).
- Ordinary Playwright suite: `10 passed, 1 skipped`. The new browser test selects runs from the
  history, posts both IDs and verifies the comparison context/metrics/configuration. The workspace
  test verifies the sidebar's expanded content offset. The skipped test is the opt-in real-service
  `@live` flow.
- `scripts/verify.ps1 -SkipE2E` passed after the existing multi-step wizard test's timeout was
  increased from five to ten seconds; it intermittently exceeded five seconds under parallel test
  worker load. The gate passed Python unit tests (`521 passed, 25 deselected`), Ruff, strict mypy
  (37 source files), frontend tests, OpenAPI consistency, production build and Compose validation.
- Existing untracked `HANDOFF.md` was not modified or staged. CP2 was subsequently committed and
  pushed before CP3 began.

## Phase 6 — P6-CP3 model registry persistence, registration and metadata API (2026-12-29)

**Status:** implemented and verified locally; ready for checkpoint commit/push. P6-CP1 and P6-CP2
remain committed and pushed. CP4 has not been started.

### Delivered

- Added migration `0007_model_registry` after `0006_training_lifecycle`. It creates owner-scoped
  `models` and immutable `model_versions`, case-insensitive model-name uniqueness per owner,
  per-model version-number and source-run uniqueness, owner-aware composite foreign keys, listing and
  history indexes, and a PostgreSQL trigger that rejects updates to version metadata.
- Added typed registry persistence and service boundaries plus authenticated APIs to create a model
  from a successful training run, append a version, list models, inspect model/version metadata and
  update a model's name or description. Ownership is enforced in queries and relational constraints.
  Private storage keys and filesystem paths are omitted from API responses; bundle download remains
  CP4 scope.
- Registration revalidates the source skops artifact and adjacent manifest, records a bounded
  provenance/configuration/evaluation snapshot, and copies the artifact/manifest into a private
  version-specific storage namespace. Publication uses private staging, integrity checks and atomic
  rename. Database failures trigger safe cleanup or a deletion-journal entry; uncertain commit
  outcomes preserve files until database state is known.
- Added owner-row locking to shared storage-quota accounting and model-row locking to sequential
  version allocation. Dataset upload, ingestion, training and model registration use the same owner
  storage accounting, including both artifact and manifest bytes for registered versions.
- Extended orphan reconciliation to scan the model namespace and protect every referenced
  model-version artifact and manifest. Dataset-deletion cascades for registered versions remain in
  CP5 scope, as specified by the plan.
- Added registry model, storage, service, router and shared-accounting unit tests, and a real
  PostgreSQL integration scenario covering successful registration, append/version concurrency,
  duplicate source-run/name rejection, failed/foreign run rejection, owner isolation, version
  immutability and quota accounting.
- Hardened `scripts/stack-smoke.ps1` so integration tests execute inside the isolated Compose network
  with the same Linux named storage volume and database credentials as the API. Added the standard
  `httpx` package to the root development test group and updated `uv.lock`. Fixed live browser checks
  for accessible numeric parameter fields, persisted dataset/version IDs and string form values.
  Training completion now invalidates the cached Experiments run list so completed jobs appear when
  the user returns to experiment history.

### Verification evidence

- Full backend suite: `539 passed, 26 deselected`. Ruff passed; strict mypy reported no issues in 46
  source files. `git diff --check` passed.
- Frontend: TypeScript passed; ESLint passed; Prettier check passed; Vitest passed (`60 passed` across
  11 files); production build passed with the existing non-blocking Vite chunk-size advisory.
- Isolated PostgreSQL/Redis/worker integration suite: `26 passed`. The Alembic migration to
  `0007_model_registry` completed successfully; PostgreSQL exercised registry constraints,
  registration, owner isolation, immutable version behavior, concurrency and storage quota.
- Live Chromium against the same isolated API and workers: `1 passed`. The flow covers registration,
  login, dataset ingestion, experiment preparation, successful training, artifact verification,
  reopening persisted experiment setup, dataset deletion and account security.
- Offline Alembic upgrade SQL generation completed through `0007_model_registry` and included the
  model-version immutability trigger. The exact isolated Compose project's containers, volumes,
  network, images and temporary override were removed and verified absent; the normal development
  Compose project was not touched.
- CP3 was owner-approved, committed and pushed. The final CP3 follow-up commit is `01319a8`
  (`ci(stack): run integration tests with shared storage`); hosted GitHub Actions run #111 passed
  Backend quality, Frontend quality and Compose integration. Existing untracked `HANDOFF.md` remains
  untouched and unstaged.

## Phase 6 — P6-CP4 bundle export and model registry UI (2026-12-29)

**Status:** owner-approved, committed and pushed. P6-CP1 through P6-CP3 remain owner-approved,
committed and pushed. Hosted CI run #111 passed the final CP3 follow-up at `01319a8`; the final CP4
follow-up is `6e96f34`, and hosted CI run #114 passed all three jobs.

### Delivered

- Added owner-scoped `GET /models/{model_id}/versions/{version_id}/bundle`. Model and version are
  resolved together under the authenticated owner predicate; unknown and foreign resources return
  the same `404` response. The response is an attachment with `application/zip`, a safe generated
  filename, `Cache-Control: private, no-store` and `X-Content-Type-Options: nosniff`.
- Added a verified ZIP builder. Before packaging it checks the saved artifact size, manifest size and
  saved metadata, then uses the existing fixed skops loader to verify artifact integrity, trust and
  compatibility. The ZIP contains exactly `model.skops`, `manifest.json`, `requirements.txt` and
  `predict.py`. Requirements are exact pins from the verified manifest plus the pandas version in
  the locked API/runtime environment. The example script uses only the fixed skops trust allowlist,
  verifies the hash and pipeline contract, and accepts raw input columns. It does not use pickle or
  joblib.
- Exports are written to a private `.downloads` directory with restrictive permissions, checked
  against the configured size/free-space boundary and removed by the response background task after
  streaming. Failed package generation removes its temporary archive.
- Replaced the Models placeholder with a registry list, model detail page and immutable version
  history. Users can register a successful artifact-bearing training run, append another successful
  run as a new version, edit only the logical model name/description, inspect saved evaluation and
  compatibility metadata, and download a version bundle. Existing versions remain immutable.
- Added a direct **Register model** action on successful runs in Experiments history, linking into the
  Models registration flow with that run preselected. Loading, empty, request failure, ineligible-run
  and registration/download states are handled in the UI.
- Regenerated the typed OpenAPI client schema for the bundle endpoint. No database migration or
  dependency/lockfile change was needed for CP4. The existing untracked `HANDOFF.md` was not changed.

### Verification evidence

- Focused bundle unit tests: `3 passed`. They inspect the exact archive members, verify the manifest
  hash and dependency pins, install the exported requirements into a fresh virtual environment and
  execute the included `predict.py`, and reject tampered artifacts and inconsistent manifest metadata.
- Focused registry router/service/bundle tests: `13 passed`. Full Python unit suite:
  `542 passed, 26 deselected`.
- Full repository verification `scripts/verify.ps1 -SkipE2E` passed: Ruff format/lint, strict mypy
  (44 source files), Python tests, frontend Prettier/ESLint/TypeScript, generated OpenAPI consistency,
  Vitest (`62 passed` across 12 files), production build, Compose configuration and `git diff --check`.
- Ordinary Playwright suite: `11 passed, 1 skipped` (the intentionally opt-in `@live` test). The
  new mocked browser workflow covers model registration, version append and bundle download.
- Isolated PostgreSQL/Redis/worker integration suite: `26 passed in 62.83s`. It exercises registry
  creation and version behavior against real PostgreSQL, verifies the ZIP endpoint's content type,
  private/no-store and nosniff headers, exact ZIP members and artifact digest, checks that temporary
  ZIP files are removed after response streaming, and verifies foreign-owner access returns `404`.
- Live Chromium against the same isolated API and workers: `1 passed in 29.2s`. The existing live
  dataset/training/artifact lifecycle flow remained green.
- The exact disposable Compose project `mccarthy-stack-smoke-20261229-071733-281aaf09` and its
  containers, volumes, network, images and temporary override were removed. The normal development
  stack and its volumes were not touched.
- Production build retains the non-blocking Vite bundle-size advisory (main JavaScript 638.38 kB;
  lazy evaluation-chart chunk 433.79 kB). Hosted CI run #114 passed all required jobs for the final
  CP4 follow-up.

**Owner review:** approved; P6-CP5 was authorized to begin on 2026-12-30.

## Phase 6 — P6-CP5 confirmed deletion and storage lifecycle (2026-12-30)

**Status:** owner-approved and being committed/pushed on 2026-12-30. P6-CP1 through P6-CP4 are
owner-approved, committed and pushed. Hosted CI run #114 passed all three jobs on the final CP4
follow-up. CP5 hosted CI will be recorded after the new push completes.

### Delivered

- Added owner-scoped deletion-impact and confirmed-delete endpoints for experiment runs, logical
  models and individual model versions. Resource impact tokens use a dedicated HMAC key context and
  bind the authenticated owner, resource type/id, canonical impact fingerprint and five-minute
  expiry. Expired, forged, cross-owner and changed-impact confirmations are rejected; stale
  confirmation returns `409` with a fresh impact and requires another review.
- Experiment deletion reports the source dataset, run, dependent registered versions, parent model
  entries, file counts/bytes and queued/running blockers. A confirmed cascade journals the run
  artifact and each registered version artifact/manifest, deletes versions first to satisfy the
  existing `ModelVersion.source_training_job_id` `RESTRICT` constraint, then deletes the run. The
  logical model remains, including when it becomes empty.
- Model deletion reports and removes all registered versions and their artifact/manifest files,
  while preserving the source experiment runs. Model-version deletion removes only the selected
  version and its files; its model and source run remain. All destructive routes use owner locking
  and row locks consistent with registration and the existing worker lifecycle.
- Extended dataset deletion preview and confirmation to include every registered version derived
  from the dataset, its source experiments, affected logical models and any models left empty.
  Dataset deletion now journals registered version artifacts/manifests and explicitly removes
  those version rows before cascading through training jobs and dataset rows.
- Added shared canonical storage-file collection, duplicate-key validation, impact aggregation and
  transactional journal upsert. Existing retry/backoff purge worker, reconciliation scan and
  owner-wide quota queries already included registry artifacts from CP3; CP5 reuses those paths so
  deleting their owning rows releases quota and the worker removes the journaled files. Added the
  ADR-0008 model-version invalidation seam; no inference cache exists until Phase 7.
- Added a reusable confirmation dialog and wired deletion review into Experiments, Models and
  model-version pages. Expanded the dataset dialog to list dependent experiments, registered
  versions and logical models left empty. Stale impacts replace the preview and reset confirmation.
  Dataset deletion now invalidates the cached training-run and model lists as well as dataset data.
- Regenerated the OpenAPI TypeScript schema. No database migration, dependency or lockfile change
  was required. A temporary root `HANDOFF.md` was used to carry the approved CP6 continuation context;
  it is retired now that Phase 6 has closed.

### Verification evidence

- Full `scripts/verify.ps1 -SkipE2E` passed: `550 passed, 26 deselected` Python tests; Ruff format
  and lint; strict mypy (48 source files); frontend Prettier, ESLint, TypeScript, generated OpenAPI
  consistency, `64 passed` Vitest tests across 12 files, production build, Compose configuration
  and `git diff --check`.
- Focused deletion UI suite passed `15 tests` across Experiments, Models and Datasets. The dataset
  impact UI test verifies that dependent runs, model versions, and the empty parent model are shown
  before confirmation.
- Isolated PostgreSQL/Redis/worker integration: `26 passed in 46.11s`. The extended registry flow
  covers stale confirmation, cross-owner not-found behavior, active-run blockers, individual
  version deletion, run-to-version cascades, model deletion, dataset-to-model-version cascades,
  empty logical model retention, concurrent model registration versus deletion, reconciler
  protection for referenced model files, and real worker-backed file purge.
- Live Chromium against the same isolated services: `1 passed in 36.1s`. Migration to
  `0007_model_registry` and API readiness succeeded.
- Disposable Compose project `mccarthy-stack-smoke-20261230-020558-4cb60b1d`, its containers,
  three volumes, network and temporary override were removed and verified absent. The normal
  development Compose project was not running and was not touched.
- Production build retains the non-blocking Vite large-main-chunk advisory (main JavaScript
  654.89 kB; lazy evaluation-chart chunk 433.79 kB). CP5 hosted GitHub Actions run #115 passed all
  three required jobs.

**P6-CP5 owner review:** approved on 2026-12-30. The owner subsequently authorized proceeding to
P6-CP6; CP6 has its own implementation, verification and closure gates below.

## P6-CP6 — Integration and Phase 6 exit (complete)

### Implementation

- Replaced the fabricated second successful comparison-run fixture in the training-worker
  integration test with a second authenticated training-job submission. The test waits for the
  actual worker to complete, verifies its persisted artifact, compares the independently trained
  runs, and rejects a pair after their saved random-seed context is deliberately made incompatible.
- Extended the live Chromium scenario to use the browser-authenticated session to submit a second
  compatible run, compare both worker-produced evaluations, register the first run as a model,
  append the second as a new immutable version, and download/check the real ZIP response before
  continuing through the existing confirmed dataset deletion and account flow.
- Extended the registry integration test with API-level same-size artifact and manifest tampering
  checks, plus a quota-exhaustion registration attempt that uses temporary database accounting
  rather than allocating a large file. Existing tests in the same suite cover owner isolation,
  failed-run registration, concurrent version allocation, registration/deletion races, stale delete
  tokens, active-run blockers and confirmed version/model/run/dataset cascades.
- Added `scripts/migration_roundtrip.py` and called it from the isolated stack smoke script. It seeds
  pre-registry owner data, downgrades `0007_model_registry` to `0006_training_lifecycle`, verifies
  the registry schema is removed without losing the seeded rows, upgrades to head and checks the
  registry constraints and immutable-version trigger.

### Verification evidence

- Final `scripts/verify.ps1 -SkipE2E` passed: `550 passed, 26 deselected` Python tests; Ruff format
  and lint; strict mypy across 48 source files; frontend Prettier, ESLint, TypeScript, generated
  OpenAPI consistency, `64 passed` Vitest tests across 12 files, production build, Compose
  configuration and `git diff --check`.
- Ordinary Playwright passed: `11 passed, 1 skipped`; the skipped test is the explicitly opt-in
  `@live` flow. A separate corrected live Chromium execution against the isolated services passed
  `1 passed` and exercised both genuine training runs, comparison, model registration, second
  version creation, ZIP download and confirmed dataset deletion.
- Isolated PostgreSQL/Redis/worker integration passed: `26 passed in 73.54s`. This includes the
  second real training execution, comparison-context rejection, registry tamper checks, quota
  exhaustion, version allocation and deletion races, confirmed cascades and actual worker-backed
  storage purge.
- The migration downgrade/upgrade round-trip passed repeatedly against disposable PostgreSQL,
  including the final clean wrapper run, preserving seeded user, dataset, dataset-version and
  training-job records.
- The first full `scripts/stack-smoke.ps1` attempt exited on a browser assertion-role mismatch;
  the corrected live run passed separately. A subsequent clean full wrapper run passed all stages:
  image build, Compose startup, Alembic migration, migration downgrade/upgrade round-trip,
  PostgreSQL/Redis/worker integration (`26 passed in 73.57s`) and live Chromium (`1 passed in
51.4s`). The exact disposable project `mccarthy-stack-smoke-20261230-034252-7cda69a2` was removed
  after exact-name confirmation; its containers, three volumes, network, tagged images and
  temporary override were verified absent. The regular development Compose project was not running
  and was not touched.
- The worker purge retry state machine is covered by the existing `test_storage_deletions.py` test
  (injected transient failure, persisted retry/backoff, then successful removal); the integration
  suite separately proves the actual Celery worker consumes confirmed-deletion journal entries.
  Orphan preservation is covered by `test_dataset_reconcile.py`, which deletes aged unreferenced
  dataset/training/model files while retaining referenced files and recent orphans.
- The production build retains the non-blocking Vite large-chunk advisory (main JavaScript
  654.99 kB; lazy evaluation-chart chunk 433.79 kB).
- Hosted GitHub Actions push run #116 completed successfully for commit
  `2d618e46b3f2480b55240b81846f4f196c231110`. Backend quality, Frontend quality and Compose
  integration all completed with `success`; the Compose cleanup step also completed successfully.

### Phase 6 closure — owner-approved 2026-12-30

P6-CP6 was reviewed and approved for closure by the owner on 2026-12-30. The checkpoint was pushed
to `main` as `2d618e46b3f2480b55240b81846f4f196c231110` (`test(phase6): complete registry integration
exit checks`), and hosted GitHub Actions run #116 passed all three required jobs. The final local
verification, migration round-trip, real PostgreSQL/Redis/worker integration, live Chromium workflow
and isolated stack cleanup are recorded above. All Phase 6 exit criteria are accepted; Phase 6 is
closed. Phase 7 remains the next planned phase and is not included in this closure.
