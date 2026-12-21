# Architecture

This document describes the repository after Phase 2 and during P3-CP6. Accepted architecture
decisions describe the intended MVP, not proof that those features already exist.
The implementation status and its evidence are tracked in [PROGRESS.md](../PROGRESS.md).

## Runtime at a glance

```mermaid
flowchart LR
    Browser[Browser]
    Frontend[React SPA / Vite dev server]
    API[FastAPI application]
    DB[(PostgreSQL 18)]
    Redis[(Redis 8)]
    Ingest[Celery ingest worker]
    Beat[Celery Beat scheduler]
    Train[Celery training worker]
    Storage[(Shared storage volume)]

    Browser --> Frontend
    Frontend -->|/api proxy| API
    API --> DB
    API --> Redis
    API -->|ingest and training queues| Redis
    Redis -->|ingest queue| Ingest
    Beat -->|ingest dispatch / storage maintenance| Redis
    Redis -->|training queue| Train
    API --> Storage
    Ingest --> Storage
    Train --> Storage
```

The diagram shows configured runtime connections. P3-CP1 adds dataset lifecycle persistence; P3-CP2
adds the authenticated HTTP API and private raw-file storage on the shared volume. P3-CP3 adds the
Celery Beat dispatcher/reconciler and dataset-processing task. The ingest worker reads the original
file from shared storage, validates/parses CSV or the first Excel worksheet, profiles columns and
atomically publishes a Parquet snapshot. It also runs startup orphan reconciliation before the
worker starts. Beat dispatches due ingestion jobs, purges the storage-deletion journal every 30
seconds and schedules daily orphan reconciliation. PostgreSQL remains authoritative for dataset,
job and deletion-journal state; Redis/Celery is only the delivery transport. P3-CP6 integration
evidence exercises the real browser-to-API-to-worker lifecycle and confirms that API-triggered
dataset deletion is consumed by the running ingest worker, which completes the raw/Parquet storage
deletion journal. The detailed scope and observed results are in the
[Phase 3 dataset plan](phase-3-dataset-plan.md) and [PROGRESS.md](../PROGRESS.md).

## Repository boundaries

| Area                         | Responsibility                    | Current implementation                                                                                                                                                                                                         |
| ---------------------------- | --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `frontend/`                  | Browser user interface            | React 19 / TypeScript SPA, authentication and account settings, dataset library/detail/upload/preview/deletion-review screens, theme and UI foundation, typed API client, unit and browser tests                               |
| `backend/mccarthy_api/`      | HTTP API and application services | FastAPI app factory, account/session services, owner-scoped dataset API, bounded upload/preview, private raw/Parquet storage, CSV/Excel parser and profiler, signed deletion-impact tokens, storage journal and reconciliation |
| `backend/migrations/`        | Database schema evolution         | Alembic baseline, user/session tables, dataset lifecycle tables and ingestion dispatch/retry metadata                                                                                                                          |
| `ml_engine/src/mccarthy_ml/` | Framework-independent ML code     | Package boundary and import restrictions; algorithms and pipeline implementation are future work                                                                                                                               |
| `compose.yaml`               | Local service orchestration       | PostgreSQL, Redis, migration gate, API, ingest worker and training worker                                                                                                                                                      |
| `docs/adr/`                  | Accepted architectural decisions  | ADR-0001 through ADR-0014; acceptance does not imply implementation                                                                                                                                                            |

The dependency direction is deliberate: the backend may depend on `mccarthy_ml`, but the ML
engine must not import FastAPI, SQLAlchemy, Celery or Redis. This keeps model preparation and
execution independent of the web and task-queue layers.

## Request and service flow

1. The browser loads the React single-page application. During local development Vite listens on
   `127.0.0.1:5173` and proxies `/api` requests to the FastAPI service at `127.0.0.1:8000`.
2. React Router owns navigation, TanStack Query owns server-state fetching and polling, and the
   generated OpenAPI types plus `openapi-fetch` provide a typed API boundary.
3. The FastAPI app factory configures request correlation and error handling. Its lifespan loads
   validated settings and creates the synchronous SQLAlchemy engine and session factory.
4. `/health/live` reports process liveness. `/health/ready` checks PostgreSQL and Redis and only
   reports ready when both dependencies respond.
5. Compose starts PostgreSQL and Redis first. The one-shot `migrate` service must complete
   successfully before the API or either worker starts.
6. The Celery application publishes to separate `ingest` and `training` queues. Each worker
   subscribes only to its assigned queue. Celery result storage is disabled; the eventual job
   lifecycle uses PostgreSQL as its source of truth. P3-CP1 persists datasets, immutable versions,
   ingestion-job state and storage-deletion journal entries. P3-CP2 adds owner-scoped dataset routes,
   raw upload storage and queued-job persistence. P3-CP3 claims due jobs, runs content validation,
   parsing and profiling on the ingest worker, then writes a private Parquet snapshot and marks the
   version ready. Heartbeat leases, bounded retries and stale-job reconciliation recover worker loss.
   P3-CP4 adds the dataset library, detail, immutable-version, profile and bounded preview UI. P3-CP5
   previews deletion impact, requires a short-lived owner-bound HMAC token, blocks active ingestion,
   and atomically writes file keys to the storage-deletion journal before cascading database rows.
   The ingest queue purges those keys idempotently with retries; startup and daily reconciliation
   remove old unreferenced raw/Parquet files after a grace period.

## Compose services and persistence

| Service         | Role                      | Current configuration                                                                                                                                  |
| --------------- | ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `postgres`      | Relational database       | PostgreSQL 18, health check, `postgres_data` volume, host binding on loopback port 5432                                                                |
| `redis`         | Celery broker             | Redis 8 Alpine, AOF enabled, bounded memory, `noeviction`, `redis_data` volume, loopback port 6379                                                     |
| `migrate`       | One-shot schema migration | Runs `alembic upgrade head`; API and workers wait for successful completion                                                                            |
| `api`           | HTTP application          | Shared backend image, port 8000 bound to loopback, readiness health check, shared `storage_data` volume                                                |
| `worker-ingest` | Ingest queue consumer     | Shared backend image; performs startup storage reconciliation, then consumes the `ingest` queue and runs Beat maintenance tasks; shared storage volume |
| `worker-train`  | Training queue consumer   | Shared backend image, dedicated `training` queue, shared storage volume                                                                                |

The named volumes are persistent across ordinary `docker compose down` / `up` cycles. Removing
them requires an explicit destructive operation. The stack-smoke script uses a unique Compose
project name so its volumes and network are separate from the normal development stack.

The frontend is currently run as a host development process; it is not a Compose service and is
not served by the backend container. There is no production reverse-proxy or production deployment
configuration yet.

## Data and job flows planned for the MVP

The intended end-to-end workflow is: authenticate, upload a dataset, create an experiment, inspect
and prepare the data, submit a training job, monitor it, evaluate and compare results, register a
model version, then deploy it and make guarded predictions. The relevant domain services and
user-facing flows are delivered phase by phase; most are not yet implemented.

The design separates slow or memory-intensive work from HTTP requests. P3-CP2 streams raw files to
private storage, hashes and atomically publishes them, then persists a dataset version and queued
job in PostgreSQL. Upload admission uses per-owner row locking and a transaction-scoped advisory
lock for the global queue cap. P3-CP3's Beat dispatcher reserves due PostgreSQL jobs before
publishing Celery messages; periodic reconciliation retries missed dispatches and requeues expired
worker leases. Atomic claims and task-ID-bound heartbeats prevent duplicate or stale workers from
finalizing a version. The parser writes batched Parquet to a staging path, checks the original raw
digest again, and atomically publishes the snapshot. The per-user quota covers both raw and Parquet
bytes. CP5 adds a reviewable deletion-impact snapshot and a five-minute owner/dataset-bound HMAC
token. Database rows and storage-deletion journal entries commit atomically; the worker removes
files after commit and retries failures. A daily reconciler catches old unreferenced staging/raw/
Parquet files without touching fresh staging data or active database references. All 21 isolated
PostgreSQL/Redis integration tests and one live Chromium test pass. CP5 is owner-approved and pushed;
hosted CI remains pending.

## Related decisions

- [ADR-0003](adr/0003-ingest-and-training-workers.md): separate workers, queues and snapshots.
- [ADR-0004](adr/0004-artifact-format-skops.md): safe model artifacts and compatibility gate.
- [ADR-0005](adr/0005-preprocessing-contract-and-matrix-format.md): preprocessing and dense/sparse data policy.
- [ADR-0006](adr/0006-live-updates-by-polling.md): polling rather than WebSockets or server-sent events.
- [Phase 3 dataset plan](phase-3-dataset-plan.md): dataset persistence, ingestion, upload and deletion checkpoint design.
- [ADR-0012](adr/0012-toolchain-baseline.md): Python, Node, frontend and quality-tool baseline.
- [ADR-0013](adr/0013-architecture-style.md): package boundaries and architecture style.
