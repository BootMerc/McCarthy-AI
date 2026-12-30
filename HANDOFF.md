# McCarthy AI — P6-CP6 handoff

- Written: 2026-12-30 (UTC+2).
- Purpose: continue Phase 6 in a new conversation, starting with P6-CP6 — Integration and Phase 6 exit.
- Repository: C:\Dev\mccarthy-ai.
- Remote: origin → BootMerc/McCarthy-AI, branch main.
- Current checkpoint: P6-CP6 (integration and Phase 6 exit) is in progress locally and uncommitted. CP5 is owner-approved and pushed as `2b0dcaae80c92753bc5c3c0783193e321aabf8e2`; hosted GitHub Actions run #115 passed all three required jobs.
- CP6 current base: `2b0dcaae80c92753bc5c3c0783193e321aabf8e2` on `main` (`origin/main` matched at the last check). CP6 changes span implementation, test and documentation files; inspect `git status` and the complete diff before proceeding.
- The full isolated stack-smoke wrapper now passes end to end, including migration round-trip, 26 real-service integration tests and the live Chromium flow; the exact disposable project was cleaned and verified absent. CP6 hosted CI after an explicitly approved push and final owner review remain outstanding. Phase 6 is not closed; do not start Phase 7 as part of CP6.

## 1. Read first and verify state

Read these files in order:

1. HANDOFF.md (this file).
2. PROGRESS.md — authoritative checkpoint status and evidence ledger.
3. docs/phase-6-model-registry-plan.md — detailed Phase 6 plan, CP6 scope and acceptance criteria.
4. docs/development_roadmap.md.
5. docs/adr/README.md, then ADR-0008 (confirmed cascade), ADR-0011 (development and verification protocol), and any ADR relevant to a proposed CP6 change.

When sources disagree, inspect the live repository and fresh command output first, then trust PROGRESS.md and the accepted ADRs, then this handoff. Report contradictions rather than silently choosing one.

In PowerShell, from the repository root, refresh the Git snapshot:

    git status -sb
    git rev-parse HEAD
    git log -5 --oneline --decorate
    git rev-list --left-right --count origin/main...HEAD
    git status --short -uall
    git diff --stat
    git diff --cached --stat

The expected base is branch `main` at the CP5 commit above, synchronized with `origin/main`; the CP6 worktree is intentionally dirty and uncommitted. Verify the actual state and inspect every changed file rather than assuming this note is current.

## 2. Working agreement

- Work one checkpoint at a time and keep implementation within the approved Phase 6 plan. Explain material changes before making them; do not expand product scope or silently change an accepted ADR.
- The owner approves checkpoint closure. The owner has authorized proceeding to CP6 in the next conversation, but that does not authorize Phase 7 or a change to CP6's acceptance criteria.
- Do not commit or push CP6 work without explicit approval. The CP5 push authorized in the previous conversation applies only to CP5 and its handoff/documentation.
- Prefer small, logically separated commits after review, with clear commit messages. Do not amend, rebase or force-push without explicit approval.
- Be precise about evidence: distinguish local verification, real-service integration, live browser verification and hosted GitHub Actions. Never call hosted CI green until the actual workflow result has been inspected.
- Never run destructive cleanup against the ordinary development stack or its volumes. For service-backed tests use scripts/stack-smoke.ps1, check that the regular Compose project is stopped first, and clean up only the exact unique disposable project name printed by the script after confirming it. Do not change WSL/Docker memory settings.
- The existing untracked HANDOFF.md from the CP1-era project was obsolete. It has been replaced by this CP6 handoff and is intended to be tracked with CP5.

## 3. Project and environment facts

McCarthy AI is a modular-monolith tabular ML platform: authenticated dataset upload and exploration, experiment configuration/training/monitoring, evaluation/comparison, model registration and versioning, verified model bundles, confirmed deletion, and (later) deployment/inference.

| Area              | Current project choice                                                                           |
| ----------------- | ------------------------------------------------------------------------------------------------ |
| Repository        | C:\Dev\mccarthy-ai (outside OneDrive)                                                            |
| Backend           | Python 3.12 only, FastAPI, Pydantic 2, SQLAlchemy 2.1, Alembic, PostgreSQL 18, psycopg 3         |
| Workers           | Celery 5.7, Redis 8, separate ingest and training queues, one backend image                      |
| ML                | pandas 3, NumPy 2.5, scikit-learn 1.9, skops; XGBoost optional                                   |
| Frontend          | Node 24 LTS, React 19, Vite 8, TypeScript 5.9, Tailwind 4, TanStack Query, Vitest and Playwright |
| Python tooling    | uv workspace, Ruff, strict mypy, pytest                                                          |
| Main branch       | main                                                                                             |
| GitHub repository | BootMerc/McCarthy-AI                                                                             |

Use PowerShell 5.1 syntax for terminal commands. Python 3.10/3.11 is not a supported workaround; the repository targets Python 3.12.

The normal local stack is defined by compose.yaml. The safe isolated verification entry point is scripts/stack-smoke.ps1; it creates a unique Compose project with its own database, Redis, storage volume, API and workers, runs the real integration suite and live Chromium workflow, then asks for the exact project name before removing its disposable resources.

## 4. Phase 6 completed work

P6-CP1 through P6-CP4 were previously approved, committed and pushed. The final CP4 follow-up was commit 6e96f34 (test(registry): wait for bundle cleanup after download); hosted GitHub Actions run #114 passed all three required jobs. CP5 adds the following:

### P6-CP5 — confirmed deletion and storage lifecycle

- Added owner-scoped deletion-impact and confirmed-delete APIs for experiment runs (/experiments/{job_id}), logical models (/models/{model_id}), and individual model versions (/models/{model_id}/versions/{version_id}).
- Resource impact tokens use a distinct HMAC-derived key context and bind owner, resource type/id, canonical impact fingerprint and a five-minute expiry. Forged, expired, cross-owner and stale confirmations are rejected. A stale confirmation returns 409 with a fresh preview; the user must review and confirm again.
- Experiment deletion previews show the source dataset, run, registered versions, affected models, file counts/bytes and queued/running blockers. Deletion journals training and registered-version artifacts/manifests, removes dependent model-version rows first to satisfy the existing RESTRICT foreign key, then deletes the run. The logical model remains even if empty.
- Model deletion removes the logical model and all registered versions/artifacts but retains source experiment runs. Individual version deletion removes only that version and its artifact/manifest, retaining its model and source run.
- Dataset impact and deletion now include derived experiments, registered versions, parent logical models (including those left empty), and registered-version artifacts/manifests. Version rows are explicitly removed before the dataset/training-job cascade.
- Added shared canonical storage-file collection, duplicate-key validation, impact aggregation and transactional purge-journal upsert. Existing purge retry/reconciliation and quota logic are reused. Added the ADR-0008 invalidation seam; actual inference-cache eviction remains Phase 7 work.
- Added a shared confirmation dialog and deletion actions in Experiments, Models and model-version details. The dataset dialog now lists dependent experiments, registered versions and logical models left empty. Dataset deletion invalidates experiment and model list caches too.
- Regenerated frontend/src/lib/api/schema.d.ts. No database migration, dependency or lockfile change was required.

### CP5 verification evidence

Observed on the final CP5 implementation tree:

- scripts/verify.ps1 -SkipE2E: 550 Python tests passed, 26 deselected; Ruff format/lint; strict mypy across 48 source files; frontend Prettier, ESLint, TypeScript, generated OpenAPI consistency; 64 Vitest tests passed across 12 files; production build; Compose configuration and git diff --check.
- Focused deletion UI flows (included in the frontend suite): 15 tests passed across Experiments, Models and Datasets.
- Real PostgreSQL/Redis/worker integration: 26 passed in 46.11s. Includes deletion of one version, run/version cascade, model cascade, dataset/model-version cascade, owner isolation, stale tokens, active training blockers, real storage purge, concurrent registration-vs-model-deletion behavior, and reconciler protection for referenced model artifact/manifest files.
- Live Chromium against the isolated API and workers: 1 passed in 36.1s. Alembic upgraded the disposable DB through 0007_model_registry; API readiness verified PostgreSQL and Redis.
- Production build retains a non-blocking Vite bundle advisory (main JavaScript 654.89 kB; lazy evaluation-chart chunk 433.79 kB).
- The final disposable Compose project was removed after exact-name confirmation. Its containers, three volumes, network, temporary override and tagged test images were verified absent. The regular development Compose project was not running and was not touched.

CP5 hosted CI is confirmed: run #115 passed all three required jobs for commit `2b0dcaae80c92753bc5c3c0783193e321aabf8e2`.

## 5. P6-CP6 — Integration and Phase 6 exit

This checkpoint's detailed scope is already accepted in docs/phase-6-model-registry-plan.md under P6-CP6 — Integration and Phase 6 exit. Use that section as the contract; do not replace it with a narrower smoke test.

### Current CP6 implementation and observed evidence

- The real training-worker integration test now submits a second compatible run through the API and waits for the worker, rather than fabricating a successful comparison record. It also checks rejection after a persisted comparison-context mismatch.
- The registry integration test now exercises same-size artifact/manifest tampering and quota exhaustion through the API. Existing cases cover failed-run rejection, owner isolation, concurrent version allocation, registration/deletion races, stale delete confirmation, active-run blockers, and version/model/run/dataset cascades.
- The live browser test now submits a second worker-backed run, compares both runs, registers the first, appends the second as an immutable version and downloads/inspects the real ZIP bundle.
- `scripts/migration_roundtrip.py` is wired into the isolated stack script and passed repeatedly against disposable PostgreSQL, including the final clean wrapper run, preserving seeded user, dataset, dataset-version and training-job rows across downgrade/upgrade.
- Final local verification passed: `550 passed, 26 deselected` Python tests; Ruff, strict mypy (48 files), Prettier, ESLint, TypeScript, OpenAPI consistency, `64` Vitest tests and production build. Ordinary Playwright passed `11 passed, 1 skipped`.
- Isolated PostgreSQL/Redis/worker integration passed `26 passed in 73.54s`. Corrected live Chromium passed `1 passed` against the same isolated services and exercised both actual training runs through the ZIP download and confirmed dataset deletion.
- The first combined stack-smoke wrapper invocation exited nonzero on a live browser locator assertion. After correcting the assertion, a subsequent clean full wrapper passed image build, Compose startup, migration, migration round-trip, `26 passed in 73.57s` backend integration and `1 passed in 51.4s` live Chromium. The exact disposable project `mccarthy-stack-smoke-20261230-034252-7cda69a2`, containers, three volumes, network, tagged images and temporary override were removed and verified absent. The regular development Compose project was not running and was not touched.
- Storage deletion retry/backoff is covered by the existing `test_storage_deletions.py` fail-once/succeed-next unit test; actual worker-backed journal purge is covered in the real integration suite. Orphan preservation is covered by `test_dataset_reconcile.py`.
- No CP6 commit/push has been made. Do not commit or push without explicit owner approval. After an approved push, inspect the actual hosted workflow and require all three jobs to pass. Phase 6 closure still requires a separate owner review.

### End-to-end workflow to prove

Using an isolated disposable Compose project and real services, exercise the complete Phase 6 path:

1. Create an account and authenticate.
2. Upload and process a dataset through the real ingest worker.
3. Prepare and train at least two compatible experiment runs.
4. Compare the compatible runs and verify incompatible comparison rejection.
5. Register models and immutable versions from successful runs.
6. Download and inspect verified model bundles, including exact archive members and hashes.
7. Exercise confirmed deletion at individual-version, model, experiment-run and dataset levels.
8. Verify that database references, storage journal state, worker purge and quota accounting agree after each cascade.

### Required negative and concurrency cases

- Owner isolation and foreign-resource 404 behavior.
- Incompatible experiment comparisons.
- Failed-run model registration rejection.
- Tampered model manifest and artifact rejection.
- Storage quota exhaustion and quota release after deletion.
- Concurrent model-version allocation/registration races.
- Stale deletion-impact token requiring a fresh review.
- Active training run blocking deletion.
- Worker purge failure/retry and eventual cleanup.
- Reconciler preserving any artifact still referenced by a model version.

### Acceptance gates

- Full Python suite, Ruff format/lint, strict mypy, frontend Prettier/ESLint/TypeScript/OpenAPI consistency/Vitest/build, ordinary Playwright suite, real PostgreSQL/Redis/worker integration and live Chromium all pass.
- Verify migration upgrade from the current database head on a disposable DB; check schema constraints and downgrade behavior without deleting owner data.
- The complete comparison → registration → version → bundle → confirmed deletion workflow passes with real files and actual worker-backed purge.
- Hosted GitHub Actions completes all required jobs successfully for the final candidate. Record observed run ID/number and job results; do not infer it from a commit push event alone.
- Reconcile PROGRESS.md, the Phase 6 plan, roadmap and ADR evidence with actual output.
- Present the complete results for owner review. Phase 6 closes only after explicit owner approval. Phase 7 is not part of CP6.

### Recommended first actions in the new conversation

1. Inspect the current diff and confirm the worktree still matches the evidence above.
2. Review the CP6 changes and acceptance evidence with the owner. Do not commit/push until expressly approved.
3. After an approved push, inspect the actual GitHub Actions run and update the evidence. Do not close Phase 6 until all gates and the separate owner review are complete.

## 6. Useful commands

Run from C:\Dev\mccarthy-ai:

    git status -sb
    git log -5 --oneline --decorate
    git rev-list --left-right --count origin/main...HEAD
    .\scripts\verify.ps1 -SkipE2E
    .\scripts\stack-smoke.ps1 -WaitTimeoutSeconds 240
    docker compose --env-file .env -f compose.yaml ps
    git diff --check
    git status --short -uall

For a full E2E run outside stack-smoke, see frontend/package.json and frontend/playwright.config.ts. The @live test is opt-in and expects the isolated API/workers to be available; prefer scripts/stack-smoke.ps1 so it gets the correct isolated environment.

## 7. Handoff starter message

Use this as the first message in the next conversation:

> Continue McCarthy AI with P6-CP6. Read HANDOFF.md, PROGRESS.md, and the complete P6-CP6 section in docs/phase-6-model-registry-plan.md from C:\Dev\mccarthy-ai. First verify the actual pushed CP5 commit, clean main state and CP5 GitHub Actions result. Then inspect current integration and browser coverage and prepare the CP6 test-gap matrix and implementation sequence against the approved CP6 acceptance criteria. CP5 is approved and pushed; do not redo it. The owner has authorized proceeding to CP6, but do not expand into Phase 7, rewrite accepted ADRs, or commit/push CP6 work without separate explicit approval. Preserve the normal development stack and use only the uniquely named disposable smoke project for destructive service-backed testing.
