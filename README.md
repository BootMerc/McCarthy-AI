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

> **Development status:** Phases 1–6 are complete. Phase 5 delivered the 14-estimator catalog, reproducible training/evaluation, durable worker execution, monitoring, and verified artifacts. Phase 6 delivered compatible-run comparison, model registration and immutable versions, portable bundle export, and confirmed deletion with storage cleanup. Phase 7 is in progress: CP1 deployment management, CP2 API-key lifecycle, and CP3 bounded inference runtime are owner-approved, pushed, and CI-verified. CP4 now implements activation preflight, deployment-key-authenticated prediction, strict one-record validation, and deactivation; it is undergoing owner review. The project remains in active development and is not yet a production-ready hosted service.

---

## Project at a glance

| Area                       | Current state                                                                                                                                                       |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Application foundation     | Backend, frontend, database migrations, worker services, and local Compose stack established                                                                        |
| Accounts and sessions      | Registration, login, protected routes, session handling, CSRF protection, and account settings implemented                                                          |
| Dataset lifecycle          | CSV/XLS/XLSX upload, background ingestion, profiling, Parquet snapshots, preview, and confirmed deletion implemented                                                |
| Machine-learning workflows | 14-estimator catalog, reproducible training/evaluation, durable workers, monitoring, run comparison, model registry, immutable versions, and verified bundle export |
| Deployment management      | Owner-scoped deployments; API-key creation, listing, revocation and rotation; activate/deactivate lifecycle                                                         |
| Activation and inference   | Verified activation preflight; deployment-scoped Bearer keys; bounded one-record inference; finite JSON-safe predictions and classification scores                  |

## Development timeline

The project is being delivered in reviewable phases. This timeline highlights the major milestones and current progression; checkpoint-level implementation evidence is tracked separately.

| Phase | Milestone                                  | Status          |
| ----- | ------------------------------------------ | --------------- |
| 01    | Project foundation                         | **Complete**    |
| 02    | Accounts and sessions                      | **Complete**    |
| 03    | Dataset ingestion and lifecycle            | **Complete**    |
| 04    | Exploration and experiment preparation     | **Complete**    |
| 05    | Training, monitoring, and safe artifacts   | **Complete**    |
| 06    | Experiments, model registry, and lifecycle | **Complete**    |
| 07    | Deployments and inference API              | **In progress** |
| 08    | Deferred framework decision                | On roadmap      |
| 09    | End-to-end MVP acceptance and hardening    | On roadmap      |

Each phase is broken into smaller checkpoints with implementation, verification, and owner-review gates. The [development roadmap](docs/development_roadmap.md) describes each phase and its checkpoint outcomes; the dedicated phase plans retain the detailed technical contracts and test evidence.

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
    Browser[Browser] --> UI[React and TypeScript]
    UI -->|Typed API requests| API[FastAPI]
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
├── docs/
│   ├── adr/                Architecture decision records
│   ├── assets/             README illustrations
│   └── ...                 Architecture, security, and phase plans
├── scripts/                Verification and isolated stack-smoke scripts
├── .github/workflows/      GitHub Actions CI
├── compose.yaml            Local service topology
├── pyproject.toml          uv workspace and Python tooling
└── PROGRESS.md             Checkpoint implementation and verification record
```

## Getting started

### Prerequisites

- Windows 11 with PowerShell, or a compatible development environment
- [Git](https://git-scm.com/)
- [Python 3.12](https://www.python.org/) managed through [uv](https://docs.astral.sh/uv/)
- [Node.js 24](https://nodejs.org/) and npm
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) with Docker Compose

### 1. Clone and install dependencies

```powershell
git clone https://github.com/BootMerc/McCarthy-AI.git
Set-Location McCarthy-AI
uv sync --all-packages
Set-Location frontend
npm ci
Set-Location ..
```

### 2. Configure the environment

```powershell
Copy-Item .env.example .env
```

Edit `.env` before starting the stack. Set distinct, randomly generated values for `SECRET_KEY`, `AUTH_RATE_LIMIT_PEPPER`, `API_KEY_PEPPER`, and `POSTGRES_PASSWORD`. The password in `DATABASE_URL` must match `POSTGRES_PASSWORD`. Keep `.env` private; it is intentionally excluded from version control and the Docker build context.

### 3. Start the backend services

```powershell
docker compose up -d --build
docker compose ps
```

The migration service must finish successfully before the API and workers start. The API is available locally at `http://127.0.0.1:8000`; its readiness endpoint is `http://127.0.0.1:8000/health/ready`.

### 4. Start the frontend

In a second PowerShell window, from the repository root:

```powershell
Set-Location frontend
npm run dev
```

Open `http://127.0.0.1:5173`. During local development, Vite proxies `/api` requests to the FastAPI service.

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

| Document                                                   | Description                                                                     |
| ---------------------------------------------------------- | ------------------------------------------------------------------------------- |
| [Development roadmap](docs/development_roadmap.md)         | Phase-level goals and acceptance direction                                      |
| [Phase 4 experiment plan](docs/phase-4-experiment-plan.md) | Experiment-preparation checkpoints and data contracts                           |
| [Phase 5 training plan](docs/phase-5-training-plan.md)     | Training, evaluation, job monitoring, and artifact checkpoint contracts         |
| [Architecture](docs/architecture.md)                       | Runtime topology, package boundaries, and data flow                             |
| [Security](docs/security.md)                               | Implemented controls, known boundaries, and production-readiness considerations |
| [Architecture decision records](docs/adr/README.md)        | Accepted design decisions and their implementation phases                       |
| [Progress record](PROGRESS.md)                             | Checkpoint status, verification evidence, and implementation history            |

## Security and project maturity

McCarthy AI is an active development project, not a production-ready hosted service. The local security baseline includes server-side sessions, CSRF protection, owner-scoped dataset access, bounded ingestion, and guarded file lifecycle operations. Production deployment still requires environment-specific security review, operational controls, and completion of the product capabilities shown in the roadmap.

Please do not include secrets, private datasets, or production credentials in issues or pull requests. Report security concerns privately to the repository owner rather than publishing exploit details.

## Development approach

Work is delivered one checkpoint at a time. Each checkpoint has a defined scope, observable acceptance criteria, technical verification, and an owner review before it is considered complete. Architectural changes are recorded in an ADR; implementation status is recorded separately from design intent.

---

<p align="center">
  <sub>McCarthy AI · From Data to Intelligence</sub>
</p>
