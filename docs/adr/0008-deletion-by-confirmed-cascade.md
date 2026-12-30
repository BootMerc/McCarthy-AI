# ADR-0008: Deletion by confirmed cascade with file cleanup

- Status: Accepted, with the owner's additional requirements recorded below
- Implemented in: Phase 3 (datasets, journal, purge task), Phase 6 (experiments, models, versions)
- Implementation status: Dataset impact, confirmed cascade, file purge and storage reconciliation
  are implemented in Phase 3 CP5. Experiment/model/version confirmed cascades and the model-version
  cache-invalidation seam are implemented locally in Phase 6 CP5 and await owner review. Deployment
  blockers and actual inference-cache eviction remain Phase 7 work. Phase 3 CP5 is owner-approved,
  committed and pushed.

## Context

Deleting a dataset, experiment, model or model version also affects everything built from it,
and the files on disk. Rows and files cannot share a database transaction. The owner requires
that the user sees every affected dataset, experiment, model, model version and deployment
before deleting, and that the associated files and artifacts are deleted as well as the rows.

## Decision

- `GET /{datasets|experiments|models|model-versions}/{id}/deletion-impact` lists everything
  that goes with the resource, grouped by type:
    - datasets and their versions
    - experiments, with job counts
    - models, including models left with no versions
    - model versions
    - deployments, with their status
    - files, with count and bytes by kind (raw upload, Parquet snapshot, model artifact)
    - blockers, such as active deployments and queued or running jobs
    - an `impact_token`
- The confirmation dialog shows exactly that list, and the delete button stays disabled while
  blockers exist. Deployments must be deactivated first.
- `DELETE ...?cascade=true&impact_token=...` recomputes the impact. If it differs from the
  token, the server returns `409` with the fresh impact, so nothing the user has not seen is
  deleted.
- In one transaction the rows are deleted and every file key is written to `storage_deletions`.
  After commit, a purge task on the ingest queue deletes the files idempotently, retries with
  backoff and marks the entries done. The database never points at a missing file, and a
  failed deletion leaves a visible entry instead of a silent orphan.
- A reconcile command, run at worker start and on demand, removes unreferenced files older than
  a grace period.
- Inference cache entries for the affected model versions are evicted first.

## Consequences

- Deletion is irreversible once confirmed. Reproducibility of deleted experiments is not kept.
- The journal table `storage_deletions` is part of the schema from Phase 3.

## Verification

Unit and isolated PostgreSQL/Redis tests assert owner scoping, stale-token rejection, blocked active
jobs, rows and files after a confirmed cascade, retries after failed file deletion, and cleanup of
old unreferenced files while preserving fresh staging and database-referenced files. The final
21-test Phase 3 integration run and one live Chromium regression passed on 2026-12-21. The owner
approved CP5 after reviewing the results; its hosted CI run is pending.
