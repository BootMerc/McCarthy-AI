# Phase 8 — P8-CP6 beta-readiness integration

**Status:** In progress, started 2027-01-02. No beta tag or public release is authorized by this checkpoint.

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
