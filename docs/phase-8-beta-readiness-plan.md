# Phase 8 — P8-CP6 beta-readiness integration

**Status:** Complete on 2027-01-02. Candidate `main` revision `2636f215e8b570db0038c621f7b33103f0e4de03` passed the CP6 readiness rehearsal. No beta tag or public release is authorized by this checkpoint.

## Objective

Rehearse the current `main` revision as a self-hosted `v0.9.0-beta` candidate. Verify a clean clone, documented configuration, Docker Compose startup, the critical product lifecycle, and operator backup/recovery procedures.

This checkpoint assesses readiness; it does not authorize publication. Creating or pushing `v0.9.0-beta`, creating a GitHub Release or publishing an image requires separate explicit owner approval.

## Work

### Clean-checkout operator rehearsal

- Use a clean checkout of the candidate `main` revision, not an existing workspace with hidden local state.
- Follow the README quickstart and environment setup exactly. Record missing prerequisites, undocumented configuration, unsafe steps or misleading defaults.
- Build and start the full Compose application. Verify migrations, API, workers, frontend proxy and readiness/health endpoints.
- Confirm database and application-storage persistence across service restart.
- Use an isolated Compose project; record its name and verify disposable containers, networks, volumes and images are cleaned up. Do not touch normal development data.

### Critical application lifecycle

Run the supported workflow against isolated real services and a real browser:

1. User creation, authentication, session behavior and owner boundaries.
2. Dataset upload and preparation.
3. Classification or regression training, status/log inspection and task-appropriate evaluation.
4. Compatible experiment comparison.
5. Model registration, immutable version append and portable bundle export/verification.
6. Deployment activation, API-key lifecycle, prediction and owner isolation.
7. Confirmed deletion and storage cleanup.

Use existing live-service and browser harnesses where possible. Record exact commands, results, skipped opt-in tests and any manual checks.

### Recovery rehearsal

- Back up PostgreSQL and application storage with the documented workflow.
- Verify manifest/hash checks and restore to an isolated target.
- Verify Redis/ephemeral queue cleanup and Alembic migration application.
- Exercise the fast-forward upgrade path and pre-upgrade backup behavior.
- Record prerequisites, limitations, expected downtime and manual operator decisions.

### Release-candidate review

- Run the repository verification script from the clean checkout.
- Verify `VERSION`, Python/npm manifests, lockfiles and FastAPI metadata remain synchronized at `0.9.0-beta`.
- Review required CI checks, version/tag validation, main-branch reachability checks and release workflow permissions.
- Review Apache-2.0 licensing, notices, contribution/security/community guidance, dependency/license inventory and secret/history audit evidence.
- Reconcile README, configuration, backup/restore, upgrade and troubleshooting guidance with the actual rehearsal.
- Classify every finding as a release blocker, accepted limitation or follow-up; do not silently expand beta scope.

## Deliverables

- Exact candidate commit SHA, environment/prerequisites and reproducible command log.
- Local verification, hosted CI, real-service/browser, backup/restore and upgrade results.
- Evidence that isolated resources were removed and normal development data was untouched.
- Updated `PROGRESS.md`, roadmap and this plan, including blockers and accepted limitations.
- A release-candidate checklist identifying complete gates and actions still requiring owner approval.

## Acceptance

- A clean checkout starts using only documented operator instructions.
- Compose services reach healthy/readiness state and persistent data survives restart.
- The critical authenticated lifecycle passes against isolated services and the browser, including model artifacts, deployment prediction and safe deletion.
- Backup/restore and fast-forward upgrade drills pass against disposable resources.
- Repository verification, required hosted CI, release-version validation and workflow-format checks pass on the candidate `main`.
- Security, licensing, release automation and operator documentation are reviewed; all outstanding issues are explicitly classified.
- No tag or GitHub Release is created during CP6. The owner reviews the readiness report and separately approves or declines publication.

## Completion evidence (2027-01-02)

### Candidate and clean-checkout setup

- Candidate commit: `2636f215e8b570db0038c621f7b33103f0e4de03` (`docs(phase-8): close CP5 and start beta readiness`). A fresh clone of `main` was created under `C:\Dev\mccarthy-ai\.cp6-clean-checkout`; the original development checkout and its data volumes were not used.
- Rehearsal host: Windows with Docker Engine 29.9.3 and Docker Compose 5.7.1. `uv sync --locked --all-packages`, `npm ci` and the README's documented Docker workflow completed. A private disposable `.env` was generated with unique random credentials; it was ignored by Git and excluded from Docker build context.
- Full `scripts/verify.ps1` passed: **628 Python tests**, **69 Vitest tests**, **11 Playwright tests passed / 1 opt-in live test skipped**, Ruff format/lint, mypy across 59 source files, TypeScript, ESLint, Prettier, generated OpenAPI consistency, production frontend build, Compose configuration and PowerShell parsing. The Vite large-chunk advisory remains non-blocking.
- `scripts/check_release_version.py` passed both the synchronized-version check and `--tag v0.9.0-beta`; npm reports `0.9.0-beta`. No dependency or lockfile changes were made after the CP5 decision.

### Real-service lifecycle and migration

- Disposable Compose project: `mccarthy-stack-smoke-20270102-041542-37538412`. PostgreSQL, Redis, API, frontend, ingestion worker and training worker became healthy; the migration gate completed at `0009_deployment_api_keys`.
- The real-service integration suite passed **26/26** tests (one non-failing Pydantic warning). The opt-in live Chromium scenario passed separately and covered account creation/login, dataset upload and preparation preview, two worker-backed training runs, comparison, model registration and immutable version append, ZIP bundle verification, deployment activation, API-key creation/rotation/revocation, authenticated prediction, deactivation/reactivation, confirmed dataset deletion, profile/password changes and sign-out-everywhere.
- The migration round-trip downgraded from `0009_deployment_api_keys` to `0006_training_lifecycle`, verified that the seeded owner, dataset, dataset version and training job remained intact, then upgraded to `0009` and verified registry, deployment and API-key constraints.
- A marker written to `/app/storage` remained present after restarting the API, frontend and both workers. All services returned healthy.
- After verification, all seven containers, three volumes, two networks, three test-image tags and the temporary Compose override for this exact project were removed and checked absent. The normal `mccarthy-ai_postgres_data`, `mccarthy-ai_redis_data` and `mccarthy-ai_storage_data` volumes remained present.

### Backup, restore and upgrade

- `scripts/backup.ps1` created `backups/cp6-rehearsal`: PostgreSQL dump **63,220 bytes**, storage archive **4,789 bytes**, **92 archive entries**. Manifest byte counts and SHA-256 hashes matched the files.
- `scripts/restore.ps1 -WhatIf` validated the recovery set without modifying data. The actual restore then replaced only the disposable project's database and storage, flushed Redis, reapplied migrations to `0009_deployment_api_keys`, recreated services and waited for them to become healthy.
- `scripts/upgrade.ps1` created and verified `backups/pre-upgrade-20270102T032147Z` (database dump **63,546 bytes**, storage archive **4,732 bytes**, 92 entries), ran `git pull --ff-only`, rebuilt images, applied the migration gate and returned all services to healthy. Previous and current source revisions were both `2636f215e8b570db0038c621f7b33103f0e4de03`; this CP6 invocation therefore exercised the no-op fast-forward/rebuild/start path, not a new code-to-code migration. The earlier P8-CP3 live upgrade drill remains the separate transition rehearsal.

### Hosted CI, security and licensing review

- GitHub Actions push runs [#236](https://github.com/BootMerc/McCarthy-AI/actions/runs/53232553151) and [#237](https://github.com/BootMerc/McCarthy-AI/actions/runs/53233047350) both ran against candidate SHA `2636f215e8b570db0038c621f7b33103f0e4de03`. Backend quality, Frontend quality and Compose integration passed in both runs.
- `VERSION`, Python PEP 440 metadata, npm package/lock metadata and FastAPI public version remain synchronized at `0.9.0-beta`; tag validation accepts exactly `v0.9.0-beta` and rejects a mismatched stable tag.
- The Apache-2.0 project license, contribution guide, Contributor Covenant, private vulnerability-reporting policy, frontend third-party notices and font license were reviewed. The dependency-license inventory is dated 2026-12-31; no dependency or lockfile changed after that review. CP2's Gitleaks history audit and GitHub security-control evidence remain the recorded repository-wide audit; CP6 added no runtime dependencies or credentials to tracked files. The temporary `.env` and backup directory are ignored and untracked.
- No release-blocking defect was found for the documented self-hosted beta scope. The CP6 run's isolated Compose stack and volumes were disposable and separate from the normal development project.

### Accepted limitations and owner decision

- This is a self-hosted development beta, not a production security certification. Exposing it beyond loopback requires an operator-managed HTTPS ingress, secure-cookie/proxy review, protected secrets, host/network hardening, monitoring, capacity review and an operational incident process.
- Backup scripts do not encrypt archives. Operators must store backups and the separate `.env`/secret material on protected, encrypted storage. The application does not yet provide MFA, email verification, account recovery, an operational audit log, malware scanning or storage encryption-at-rest; these remain production-hardening decisions in `docs/security.md`.
- CP6 created no `v0.9.0-beta` tag, GitHub Release or container publication. Candidate readiness is established; publication still requires separate explicit owner approval.

## Out of scope

- Publishing `v0.9.0-beta` without separate approval.
- Publishing container images or adding paid hosting/registry dependencies.
- Adding PyTorch or Hugging Face; ADR-0015 excludes them from beta scope.
- Unrelated product features or API/schema changes.
- Declaring the product stable; `v1.0.0` remains the Phase 9 release target.

## Execution protocol

Work through the sections in order. Fix only verified release-blocking defects, add regression coverage and rerun affected checks plus the full verification gate. Stop for owner review when the readiness report is complete.

## Source-control and CI workflow

Owner-approved checkpoint changes may be pushed directly to `main` when the required status checks
are already present on the commit. For a new commit, push it to a validation branch first, wait for
Backend quality, Frontend quality and Compose integration to pass, then fast-forward that same
tested commit to `main`. A pull request is optional and is not required for routine checkpoints.

## Initial baseline

P8-CP6 starts from the CP5-complete `main` revision `b72c0ea958bc842c7f3207e1261a5ca60af68e6a`. The final candidate revision and all verification evidence will be recorded when CP6 closes.
