# Architecture

This document describes the current runtime after Phase 7. Accepted architecture decisions describe
the governing contracts; implementation status and verification evidence are tracked in
[PROGRESS.md](../PROGRESS.md) and the phase plans.

## Runtime at a glance

```mermaid
flowchart LR
    Browser[Browser]
    Frontend[Nginx / React SPA]
    API[FastAPI application]
    DB[(PostgreSQL 18)]
    Redis[(Redis 8)]
    Ingest[Celery ingest worker]
    Beat[Celery Beat scheduler]
    Train[Celery training worker]
    Storage[(Shared storage volume)]

    Browser -->|HTML, JS and same-origin /api requests| Frontend
    Frontend -->|strip /api and proxy| API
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

The production frontend image builds the Vite application and serves its static assets from an
unprivileged Nginx process. The browser uses one origin for the SPA and API. Nginx forwards `/api/*`
to FastAPI after removing the `/api` prefix, matching the Vite development proxy. Session cookies
therefore remain host-only and same-origin; the frontend does not need a separate API origin.

The Nginx-to-API connection uses a dedicated Compose network and a fixed proxy address. Compose
configures only that address as a trusted proxy for `X-Forwarded-For`, so authentication rate limits
can distinguish browser client addresses without trusting arbitrary forwarded headers. PostgreSQL
remains authoritative for application, job and deletion-journal state; Redis/Celery is delivery
transport for the isolated ingestion and training queues.

## Repository boundaries

| Area                         | Responsibility                      | Current implementation                                                                                                                                                                                                         |
| ---------------------------- | ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `frontend/`                  | Browser user interface and delivery | React 19 / TypeScript SPA, typed API client, unit/browser tests, multi-stage production Docker build and Nginx reverse-proxy configuration                                                                                     |
| `backend/mccarthy_api/`      | HTTP API and application services   | FastAPI app factory, account/session services, owner-scoped dataset API, bounded upload/preview, private raw/Parquet storage, CSV/Excel parser and profiler, signed deletion-impact tokens, storage journal and reconciliation |
| `backend/migrations/`        | Database schema evolution           | Alembic migrations for accounts/sessions, dataset ingestion, training jobs, model registry, deployments and deployment API keys                                                                                                |
| `ml_engine/src/mccarthy_ml/` | Framework-independent ML code       | Tabular preprocessing, scikit-learn and optional XGBoost estimators, task-specific evaluation, and safe skops artifact serialization                                                                                           |
| `compose.yaml`               | Self-hosted service orchestration   | PostgreSQL, Redis, migration gate, API, frontend proxy, ingest worker and training worker                                                                                                                                      |
| `docs/adr/`                  | Accepted architectural decisions    | ADR-0001 through ADR-0014; acceptance does not imply implementation                                                                                                                                                            |

The dependency direction is deliberate: the backend may depend on `mccarthy_ml`, but the ML
engine must not import FastAPI, SQLAlchemy, Celery or Redis. This keeps model preparation and
execution independent of the web and task-queue layers.

## Request and service flow

1. In the self-hosted Compose runtime, the browser loads the React single-page application from
   Nginx at `127.0.0.1:3000`. Nginx proxies same-origin `/api/*` requests to FastAPI after stripping
   the `/api` prefix. During source development, Vite listens on `127.0.0.1:5173` and uses the same
   proxy-path behavior against the host API at `127.0.0.1:8000`.
2. React Router owns navigation, TanStack Query owns server-state fetching and polling, and the
   generated OpenAPI types plus `openapi-fetch` provide a typed API boundary.
3. The FastAPI app factory configures request correlation and error handling. Its lifespan loads
   validated settings and creates the synchronous SQLAlchemy engine and session factory.
4. The FastAPI app enforces account/session authentication, CSRF protection for cookie-authenticated
   writes, owner-scoped resource access and bounded request handling. `/health/live` reports process
   liveness; `/health/ready` checks PostgreSQL and Redis.
5. Compose starts PostgreSQL and Redis first. The one-shot `migrate` service must complete
   successfully before the API or either worker starts. PostgreSQL is the durable source of truth;
   Redis/Celery transports asynchronous work and does not own job lifecycle state.
6. Upload requests stream private raw files to shared storage and persist dataset/version and ingest
   job state. The ingestion worker validates and profiles CSV or Excel content, writes an immutable
   Parquet snapshot, and reconciles failed or orphaned storage operations. Confirmed deletion uses a
   short-lived owner-bound HMAC confirmation and a transactional storage-deletion journal; the
   worker purges files idempotently with retries.
7. Training jobs consume ready Parquet snapshots and saved experiment configuration from PostgreSQL.
   Preprocessing is fitted on training rows only, task-specific evaluation is computed from actual
   predictions, and the fitted pipeline plus estimator are stored as verified skops artifacts with
   manifests and digests. Ingestion and training use separate Celery queues and workers.
8. Model registry entries retain immutable, numbered versions and source-run provenance. A deployment
   binds to one immutable version. Activation verifies the artifact and runs a schema-derived
   self-check; the prediction endpoint accepts a deployment-scoped Bearer API key and one raw-feature
   record, with bounded artifact caching, concurrency, request size and execution deadlines.

## Compose services and persistence

| Service         | Role                         | Current configuration                                                                                                                                  |
| --------------- | ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `postgres`      | Relational database          | PostgreSQL 18, health check, `postgres_data` volume, host binding on loopback port 5432                                                                |
| `redis`         | Celery broker                | Redis 8 Alpine, AOF enabled, bounded memory, `noeviction`, `redis_data` volume, loopback port 6379                                                     |
| `migrate`       | One-shot schema migration    | Runs `alembic upgrade head`; API and workers wait for successful completion                                                                            |
| `api`           | HTTP application             | Shared backend image, port 8000 bound to loopback, readiness health check, shared `storage_data` volume, dedicated frontend-proxy network              |
| `frontend`      | Browser UI and reverse proxy | Multi-stage Vite build, unprivileged Nginx, port 3000 bound to loopback, `/api` reverse proxy, dedicated proxy identity for client-IP trust            |
| `worker-ingest` | Ingest queue consumer        | Shared backend image; performs startup storage reconciliation, then consumes the `ingest` queue and runs Beat maintenance tasks; shared storage volume |
| `worker-train`  | Training queue consumer      | Shared backend image, dedicated `training` queue, shared storage volume                                                                                |

The named volumes are persistent across ordinary `docker compose down` / `up` cycles. Removing
them requires an explicit destructive operation. The stack-smoke script uses a unique Compose
project name so its volumes, networks and containers are separate from the normal development stack.

Only the frontend port is intended for browser access. It binds to loopback by default; the API,
PostgreSQL and Redis host ports are also loopback-only for local diagnostics and development. The
dedicated proxy subnet and address are configurable in `.env` in case they overlap with another
Docker network. When changing them, keep `FRONTEND_PROXY_IP` inside `FRONTEND_PROXY_SUBNET`.

## Data and job flows

The main workflow now covers account creation and login, dataset ingestion and exploration,
experiment preparation, asynchronous training and monitoring, evaluation and comparison, model
registration and export, deployment activation and guarded single-record prediction. Phase 8 prepares
the self-hosted `v0.9.0-beta` and resolves the deferred model-framework decision; Phase 9 is the stable
`v1.0.0` acceptance and operational-hardening gate. See the [development roadmap](development_roadmap.md).

The design separates slow or memory-intensive work from HTTP requests. Upload admission, worker
dispatch, leases, bounded retries, artifact verification, owner isolation and confirmed deletion
are enforced at their relevant API/database/worker boundaries. PostgreSQL owns durable lifecycle
state, while Redis/Celery transports work to dedicated ingestion and training queues. The phase plans
and [PROGRESS.md](../PROGRESS.md) contain the checkpoint-level contracts and test evidence.

## Related decisions

- [ADR-0003](adr/0003-ingest-and-training-workers.md): separate workers, queues and snapshots.
- [ADR-0004](adr/0004-artifact-format-skops.md): safe model artifacts and compatibility gate.
- [ADR-0005](adr/0005-preprocessing-contract-and-matrix-format.md): preprocessing and dense/sparse data policy.
- [ADR-0006](adr/0006-live-updates-by-polling.md): polling rather than WebSockets or server-sent events.
- [Phase 3 dataset plan](phase-3-dataset-plan.md): dataset persistence, ingestion, upload and deletion checkpoint design.
- [ADR-0012](adr/0012-toolchain-baseline.md): Python, Node, frontend and quality-tool baseline.
- [ADR-0013](adr/0013-architecture-style.md): package boundaries and architecture style.
