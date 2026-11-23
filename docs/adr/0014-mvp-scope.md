# ADR-0014: MVP scope

- Status: Accepted
- Applies to: all phases

## Context

The product must prove a complete workflow end to end before it grows. A large collection of
unfinished features is worse than a working path.

## Decision

**In the MVP**
- The full 16-step definition of done: register, log in, upload a real dataset, explore it,
  choose a target, configure preprocessing, pick an algorithm, train asynchronously, monitor,
  evaluate, compare experiments, register and download the model, deploy it and get
  predictions.
- Authentication with server-side sessions.
- CSV, XLSX and XLS ingestion.
- Profiling with histogram, bar and class-distribution, box plot, correlation heatmap and
  missing-value charts.
- Cleaning, encoding, scaling and splitting as specified, with dense and sparse matrices.
- All 14 scikit-learn and XGBoost algorithms through the catalog, each with a smoke test.
- Asynchronous training with stage status, logs, failure isolation and cancellation of queued
  jobs and at stage boundaries.
- Metrics, curves and experiment comparison.
- A registry with versions and a downloadable bundle (artifact, manifest, requirements and an
  example script).
- Deployments with API keys, rate limiting, guardrails and metadata-only prediction logs.
- Dashboard and activity feed, confirmed cascade deletion, and CI.

**Out until after the MVP**
- PyTorch and Hugging Face, clustering, hyperparameter search and cross-validation.
- WebSockets, S3 storage, batch prediction and model import.
- Teams and sharing, email flows, time-aware splits and drift monitoring.

## Consequences

Anything outside the list needs a new decision before work on it starts.

## Verification

Phase 9 runs the full 16-step workflow end to end.
