# McCarthy AI

<p align="center">
  <img src="docs/assets/mccarthy-overview.svg" alt="McCarthy AI — a visual overview of data moving through a structured machine-learning workspace" width="100%" />
</p>

<p align="center">
  <strong>From raw data to deployable intelligence.</strong><br />
  A self-hosted platform in development for building, evaluating, managing, and preparing machine-learning models for deployment.
</p>

<p align="center">
  <a href="https://github.com/BootMerc/McCarthy-AI/actions/workflows/ci.yml"><img src="https://github.com/BootMerc/McCarthy-AI/actions/workflows/ci.yml/badge.svg" alt="CI status" /></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/React-19-149ECA?style=flat-square&logo=react&logoColor=white" alt="React 19" />
  <img src="https://img.shields.io/badge/FastAPI-API-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker Compose" />
</p>

McCarthy AI brings the tabular machine-learning workflow into one self-hosted workspace: manage data, prepare experiments, train and evaluate models, compare runs, register immutable model versions, export verified model bundles, and serve bounded one-record predictions from activated deployments.

> **Development status:** Phases 1–7 are complete; Phase 7 was formally closed on 2026-12-31 after all six checkpoints were pushed and CI-verified. Phase 8 prepares the `v0.9.0-beta` self-hosted beta, and Phase 9 targets the `v1.0.0` stable release. The current source version is recorded in [`VERSION`](VERSION); a matching Git tag is required to publish a release. The project is self-hosted: each operator runs an independent copy and supplies their own compute, database and storage. It is under active development and is not presented as a managed or production-hosted service.

---

## Project at a glance

| Area                       | Current state                                                                                                                                                       |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Application foundation     | Backend, frontend, database migrations, worker services, and local Compose stack established                                                                        |
| Accounts and sessions      | Registration, login, protected routes, session handling, CSRF protection, and account settings implemented                                                          |
| Dataset lifecycle          | CSV/XLS/XLSX upload, background ingestion, profiling, Parquet snapshots, preview, and confirmed deletion implemented                                                |
| Machine-learning workflows | 14-estimator catalog, reproducible training/evaluation, durable workers, monitoring, run comparison, model registry, immutable versions, and verified bundle export |
| Deployment management      | Owner-scoped deployments; frontend create/detail/list; activate/deactivate; API-key create, one-time reveal, rotation and revocation                                |
| Activation and inference   | Verified activation preflight; deployment-scoped Bearer keys; bounded one-record inference; finite JSON-safe predictions and classification scores                  |

## Development timeline

The project is being delivered in reviewable phases. This timeline highlights the major milestones and current progression; checkpoint-level implementation evidence is tracked separately.

| Phase | Milestone                                  | Release target | Status       |
| ----- | ------------------------------------------ | -------------- | ------------ |
| 01    | Project foundation                         | —              | **Complete** |
| 02    | Accounts and sessions                      | —              | **Complete** |
| 03    | Dataset ingestion and lifecycle            | —              | **Complete** |
| 04    | Exploration and experiment preparation     | —              | **Complete** |
| 05    | Training, monitoring, and safe artifacts   | —              | **Complete** |
| 06    | Experiments, model registry, and lifecycle | —              | **Complete** |
| 07    | Deployments and inference API              | —              | **Closed**   |
| 08    | Self-hosted beta and open-source readiness | `v0.9.0-beta`  | Active       |
| 09    | Stable 1.0 release and MVP hardening       | `v1.0.0`       | On roadmap   |

Each phase is broken into smaller checkpoints with implementation, verification, and owner-review gates. The [development roadmap](docs/development_roadmap.md) describes each phase and its checkpoint outcomes; the dedicated phase plans retain the detailed technical contracts and test evidence.

## Release process

Release versions are synchronized through [`VERSION`](VERSION). The matching `v*` Git tag triggers
the release workflow, which validates every package manifest, calls the complete CI workflow, and
creates a GitHub Release with generated notes only after all checks pass. Prerelease tags are
published as prereleases. Creating or pushing a release tag is a maintainer-controlled action; the
current beta source is not considered published until that tag has been approved and released. See
the [Phase 8 release plan](docs/phase-8-release-plan.md) for the exact contract.

### Phase 5 — Training, monitoring, and safe artifacts

Phase 5, closed on 2026-12-27, turned the experiment configuration from Phase 4 into a real, reproducible training run. It delivered:

- A framework-independent catalog of 14 classification and regression estimators, with typed options, task compatibility checks, and explicit dense/sparse support. XGBoost remains optional and is never silently substituted when unavailable.
- A shared preparation and training path that fits preprocessing and the estimator on training data only, then evaluates on the appropriate validation and held-out test partitions.
- Durable, owner-scoped training jobs stored in PostgreSQL and dispatched to a dedicated Celery training queue, separate from ingestion. Atomic claims, heartbeat leases, bounded retries, worker-loss recovery, resource admission, and safe cancellation govern execution.
- Authenticated run monitoring with lifecycle stages, incremental logs, evaluation metrics and curves, and browser polling that stops at terminal states.
- Verified model artifacts containing the fitted preprocessing pipeline and estimator together. The skops-only format, fixed trust allowlist, manifest, dependency versions, file size and SHA-256 checks establish the safe save/load boundary.

All six Phase 5 checkpoints are owner-approved, committed and pushed. GitHub Actions run #68 passed Backend quality, Frontend quality and Compose integration. See the [Phase 5 training plan](docs/phase-5-training-plan.md) for checkpoint scope and evidence.

### Phase 6 — Experiments, model registry, and lifecycle

Phase 6, closed on 2026-12-30, completed the workflow after a model has been trained. It delivered:

- Owner-scoped comparison of two to four successful runs. Comparisons enforce a common evaluation context (dataset version, task, target, split, seed and pre-split row-selection settings), show task-specific metrics, and surface the model/preprocessing differences that explain each result.
- Experiment history selection and comparison views for classification and regression, including explicit handling for missing metrics and incompatible selections.
- A persistent model registry. A successful run can create a model or append a new immutable, numbered version. Each version retains its source-run provenance, evaluation snapshot, artifact digest and dependency metadata; registered copies count toward storage quota.
- Portable, verified ZIP exports containing `model.skops`, `manifest.json`, `requirements.txt`, and a safe example `predict.py`. The download path rechecks the artifact and manifest and does not use pickle/joblib.
- Owner-visible, signed-impact confirmation for deleting an experiment run, model, model version or dataset. Cascades journal affected artifacts/manifests for retryable worker cleanup; stale confirmations and active-work blockers prevent unsafe deletion, while reconciliation protects referenced files.

All six Phase 6 checkpoints are owner-approved, committed and pushed. The final integration checkpoint passed the local verification suite, migration downgrade/upgrade round-trip, isolated PostgreSQL/Redis/worker tests and live Chromium workflow. GitHub Actions run #116 passed Backend quality, Frontend quality and Compose integration for CP6 commit [`2d618e4`](https://github.com/BootMerc/McCarthy-AI/commit/2d618e46b3f2480b55240b81846f4f196c231110). The closure record is in the [Phase 6 model-registry plan](docs/phase-6-model-registry-plan.md).

### Phase 7 — Deployments and inference API (closed 2026-12-31)

Phase 7 completed the path from an immutable registered model version to a managed, API-accessible
deployment. All six checkpoints are owner-approved, committed, pushed and CI-verified. The phase
closed after GitHub Actions run #216 passed Backend quality, Frontend quality and Compose integration.
Phase 7 has **no separate release version**; the next planned release is the Phase 8 beta.

It delivered:

- Owner-scoped deployment records tied to immutable model versions, with safe creation, listing,
  inspection and confirmed-deletion cascades.
- Deployment-scoped API keys generated with 256-bit secrets, stored only as pepper-keyed HMAC
  digests, shown only once, and supporting rotation, grace periods and immediate revocation.
- Verified inference loading with artifact-integrity checks, a bounded single-flight cache, global
  and per-deployment concurrency limits, request-size/string limits and distinct execution deadlines.
- Activation preflight and a schema-derived self-check, followed by authenticated single-record
  prediction using deployment-scoped Bearer keys.
- A deployment management UI for creating deployments, activation/deactivation, one-time key
  delivery, rotation/revocation and copyable prediction examples.

The final local exit evidence included 617 backend and ML-engine unit tests, 26 real-service
integration tests, 69 frontend tests and a live Chromium lifecycle test. Hosted CI run #216 passed
all three jobs. See the [Phase 7 deployment plan](docs/phase-7-deployment-plan.md) and
[PROGRESS.md](PROGRESS.md) for the full checkpoint history and evidence.

## What is implemented

| Capability               | Included today                                                                                                                      |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------- |
| User accounts            | Registration and login, Argon2id password hashing, server-side sessions, session revocation, and account settings                   |
| Browser security         | HttpOnly session cookies, session-bound CSRF protection, protected routes, and Redis-backed authentication throttling               |
| Dataset management       | Owner-scoped library, dataset details, rename, immutable versions, upload feedback, and storage quota visibility                    |
| File ingestion           | CSV, XLSX, and XLS validation and parsing on a dedicated worker; row and column limits are enforced                                 |
| Data inspection          | Column profiles, bounded previews, and Parquet snapshots; identifier text such as leading-zero values is preserved during ingestion |
| Dataset lifecycle safety | Deletion-impact review, explicit confirmation, stale-impact protection, retryable file cleanup, and orphan reconciliation           |
| Experiment history       | Persistent owner-scoped training-run history, setup reopening, and comparison of compatible successful runs                         |
| Model registry           | Model registration, immutable version history, source-run provenance, and quota-accounted version artifacts                         |
| Portable model bundles   | Verified ZIP export with model artifact, manifest, pinned requirements, and safe example prediction script                          |
| Registry lifecycle       | Confirmed run/model/version deletion, dataset cascades, retryable storage purge, and referenced-file protection                     |
| Engineering safeguards   | Typed API contract, migrations, resource limits, automated checks, and isolated real-service integration tests                      |

The completed dataset, training, comparison, registration, bundle-export and deletion workflows are exercised with automated checks. The Phase 6 exit path was verified against isolated PostgreSQL, Redis and Celery workers, plus a live Chromium browser flow. Exact checkpoint evidence is maintained in [PROGRESS.md](PROGRESS.md) and the phase plans.

## Architecture

McCarthy AI keeps the browser/API boundary separate from background processing and keeps the machine-learning package independent of the web framework. PostgreSQL is the source of truth for application and job state; Redis and Celery provide queue transport.

```mermaid
flowchart LR
    Browser[Browser] --> UI[Nginx and React SPA]
    UI -->|Same-origin /api proxy| API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> Redis[(Redis)]
    API --> Files[(Shared storage)]
    Redis --> Ingest[Ingestion worker]
    Ingest --> DB
    Ingest --> Files
    Redis -. Training queue service .-> Train[Training worker]

    classDef active fill:#153a36,stroke:#39b8a5,color:#f2fffc
    classDef foundation fill:#202b40,stroke:#8197bc,color:#f4f7ff
    class UI,API,DB,Redis,Files,Ingest,Train active
    class Browser foundation
```

The training worker is part of the isolated service topology. The authenticated experiment-to-training workflow now submits jobs to that worker and presents live status, evaluation metrics and verified artifact availability.

In the self-hosted production Compose topology, Nginx serves the built React application and proxies
same-origin `/api/*` requests to FastAPI. The proxy uses a dedicated Compose network and fixed address;
the API trusts forwarded client addresses only from that proxy. This keeps browser session and CSRF
requests on one origin without trusting arbitrary forwarded headers. See
[Architecture](docs/architecture.md) for the complete runtime topology.

### Technology

| Layer                 | Technologies                                                                                  |
| --------------------- | --------------------------------------------------------------------------------------------- |
| Frontend              | React 19, TypeScript, Vite, Tailwind CSS 4, Radix UI, React Router, TanStack Query            |
| API                   | Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, Uvicorn                                  |
| ML package            | Isolated Python workspace package; NumPy, pandas, scikit-learn, and skops dependency baseline |
| Background processing | Celery, Redis, separate ingestion and training queues                                         |
| Data and storage      | PostgreSQL 18, Redis 8, Parquet, shared Docker volume                                         |
| Tooling and delivery  | uv, npm, Docker Compose, Ruff, mypy, pytest, Vitest, Playwright, GitHub Actions               |

The `ml_engine/` package is intentionally independent of FastAPI, SQLAlchemy, Celery, and Redis. This keeps future model preparation and execution logic reusable and testable outside the web application.

## Repository structure

```text
.
├── backend/
│   ├── mccarthy_api/       FastAPI application, services, and Celery tasks
│   ├── migrations/         Alembic configuration and schema revisions
│   └── tests/              Unit and real-service integration tests
├── ml_engine/
│   ├── src/mccarthy_ml/    Framework-independent ML package
│   └── tests/
├── frontend/              React and TypeScript single-page application
│   └── public/licenses/   Third-party dependency notices and Geist OFL license
├── docs/
│   ├── adr/                Architecture decision records
│   ├── assets/             README illustrations
│   └── ...                 Architecture, security, phase plans, and license inventory
├── scripts/                Verification, stack-smoke, backup, restore, upgrade, and license scripts
├── .github/workflows/      GitHub Actions CI
├── LICENSE                 Apache License 2.0 for original project work
├── CONTRIBUTING.md         Contributor setup and pull-request workflow
├── CODE_OF_CONDUCT.md      Community standards
├── SECURITY.md             Private vulnerability reporting policy
├── compose.yaml            Local service topology
├── pyproject.toml          uv workspace and Python tooling
└── PROGRESS.md             Checkpoint implementation and verification record
```

## Run the self-hosted application

### Prerequisites

- Windows, macOS or Linux
- [Git](https://git-scm.com/)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) or Docker Engine with the Compose plugin

The normal run path needs Docker only. Python, Node.js, uv and npm are needed only for development and verification.

### 1. Clone the repository

```shell
git clone https://github.com/BootMerc/McCarthy-AI.git
cd McCarthy-AI
```

### 2. Configure the environment

```shell
cp .env.example .env
```

In Windows PowerShell, use `Copy-Item .env.example .env` instead.

Before starting the application, edit `.env` and replace the placeholder values for `SECRET_KEY`,
`AUTH_RATE_LIMIT_PEPPER`, `API_KEY_PEPPER` and `POSTGRES_PASSWORD` with four distinct,
cryptographically random values. The password in `DATABASE_URL` must match `POSTGRES_PASSWORD`.
Keep `.env` private; it is excluded from version control and the Docker build context.

### 3. Build and start the complete application

```shell
docker compose up --detach --build
docker compose ps
```

Compose builds the frontend and backend images, starts PostgreSQL and Redis, applies database
migrations, then starts the API, ingestion worker, training worker and frontend reverse proxy. Open
`http://127.0.0.1:3000` in your browser. The API readiness endpoint is available to the local host
at `http://127.0.0.1:8000/health/ready`.

### Stop the application

Stop the containers without deleting application data:

```shell
docker compose down
```

PostgreSQL, Redis and uploaded/model files are held in named Docker volumes and survive ordinary
`docker compose down` operations. **Do not run `docker compose down --volumes` unless you intend to
permanently delete that instance's database, Redis state and stored files.**

### Back up, restore and upgrade

After configuring `.env` and starting the stack, create a consistent database and file-volume backup:

```powershell
.\scripts\backup.ps1
```

The backup contains a PostgreSQL dump, the application storage archive, and a SHA-256 manifest.
The `.env` file and application secrets are excluded and must be protected separately. Backups are
not encrypted by the script; store them on encrypted, access-controlled storage. See the
[self-hosted operations runbook](docs/operations.md) for recovery boundaries and restore instructions.

To update an existing clone safely, first commit or stash local changes, then run:

```powershell
.\scripts\upgrade.ps1
```

The upgrade script backs up the database and file volume before pulling code, rebuilding images and
applying migrations. It requires a clean Git working tree. A failed upgrade is not automatically
rolled back; follow the documented recovery procedure using the pre-upgrade backup.

The default frontend binding is `127.0.0.1:3000`, so it is accessible only from the host machine.
Do not change it to a public or LAN-facing address without putting the app behind HTTPS and reviewing
the production settings in [Security](docs/security.md).

## Development setup

For source development, install Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 24 and npm.
Then run `uv sync --all-packages` from the repository root and `npm ci` from `frontend/`. Start the
backend services with `docker compose up --detach --build api worker-ingest worker-train`, then run
`npm run dev` from `frontend/`; Vite serves `http://127.0.0.1:5173` and proxies `/api` to the API.

## Verification

Run the full local quality gate from the repository root after installing frontend dependencies and creating `.env`:

```powershell
.\scripts\verify.ps1
```

To omit the Playwright browser test when Chromium is not installed:

```powershell
.\scripts\verify.ps1 -SkipE2E
```

The script checks the Python workspace, formatting, linting, typing, tests, frontend formatting and quality checks, generated API types, production build, and Compose configuration. It does not start or remove Docker containers.

For real PostgreSQL, Redis, worker, and browser integration checks, use the isolated stack smoke test:

```powershell
.\scripts\stack-smoke.ps1
```

This script requires Docker Compose 2.24.4 or newer and a configured `.env`. It refuses to run while the regular development Compose project is active, creates a separate disposable project, and asks for that project's exact generated name before cleanup. It does not target the regular project's volumes.

## Project documentation

| Document                                                      | Description                                                                     |
| ------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| [Development roadmap](docs/development_roadmap.md)            | Phase-level goals and acceptance direction                                      |
| [Phase 7 deployment plan](docs/phase-7-deployment-plan.md)    | Closed deployment, API-key, inference and frontend checkpoint contracts         |
| [Phase 4 experiment plan](docs/phase-4-experiment-plan.md)    | Experiment-preparation checkpoints and data contracts                           |
| [Phase 5 training plan](docs/phase-5-training-plan.md)        | Training, evaluation, job monitoring, and artifact checkpoint contracts         |
| [Architecture](docs/architecture.md)                          | Runtime topology, package boundaries, and data flow                             |
| [Security](docs/security.md)                                  | Implemented controls, known boundaries, and production-readiness considerations |
| [Architecture decision records](docs/adr/README.md)           | Accepted design decisions and their implementation phases                       |
| [Progress record](PROGRESS.md)                                | Checkpoint status, verification evidence, and implementation history            |
| [Contributing](CONTRIBUTING.md)                               | Development setup, verification requirements, and pull-request expectations     |
| [Code of Conduct](CODE_OF_CONDUCT.md)                         | Community behavior and reporting process                                        |
| [Security policy](SECURITY.md)                                | Supported versions and private vulnerability reporting                          |
| [Third-party license inventory](docs/third-party-licenses.md) | Third-party dependency license review and frontend notices                      |
| [Operations runbook](docs/operations.md)                      | Backup, restore, upgrades, migrations and operator recovery                     |

## License

Unless a file or component states otherwise, McCarthy AI's original project code and documentation
are licensed under the [Apache License, Version 2.0](LICENSE). The license does not replace or
change the separate licenses and terms that apply to third-party dependencies, datasets, pretrained
models, fonts or other external assets. Review those terms before redistributing them.

The production frontend serves its generated third-party dependency notices at
`/licenses/THIRD_PARTY_NOTICES.txt` and the Geist font license at `/licenses/OFL-1.1.txt`.

## Security and project maturity

McCarthy AI is an active development project, not a managed hosted service or a production security certification. Its implemented baseline includes server-side sessions, CSRF protection, owner-scoped data and model lifecycles, bounded ingestion and training, verified model artifacts, deployment-scoped API keys and guarded inference. Operators remain responsible for host security, HTTPS ingress when exposing the app beyond loopback, backups, monitoring, capacity and incident response.

Please do not include secrets, private datasets, or production credentials in issues or pull requests. Report security concerns through the private process in [SECURITY.md](SECURITY.md), not public issues.

## Development approach

Work is delivered one checkpoint at a time. Each checkpoint has a defined scope, observable acceptance criteria, technical verification, and an owner review before it is considered complete. Architectural changes are recorded in an ADR; implementation status is recorded separately from design intent.

---

<p align="center">
  <sub>McCarthy AI · From Data to Intelligence</sub>
</p>
