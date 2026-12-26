# McCarthy AI

<p align="center">
  <img src="docs/assets/mccarthy-overview.svg" alt="McCarthy AI — a visual overview of data moving through a structured machine-learning workspace" width="100%" />
</p>

<p align="center">
  <strong>From raw data to deployable intelligence.</strong><br />
  A self-hosted platform in development for building, evaluating, and serving machine-learning models.
</p>

<p align="center">
  <a href="https://github.com/BootMerc/McCarthy-AI/actions/workflows/ci.yml"><img src="https://github.com/BootMerc/McCarthy-AI/actions/workflows/ci.yml/badge.svg" alt="CI status" /></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/React-19-149ECA?style=flat-square&logo=react&logoColor=white" alt="React 19" />
  <img src="https://img.shields.io/badge/FastAPI-API-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker Compose" />
</p>

McCarthy AI is being built to bring the tabular machine-learning workflow into one place: manage data, prepare experiments, train and evaluate models, keep versioned artifacts, and expose selected models through an inference API. The project is self-hosted by design, with a modular Python backend, a separate machine-learning package, and a typed web interface.

> **Development status:** the foundation, account experience, dataset lifecycle, exploration, and experiment preparation are implemented. Phase 5's 14-estimator catalog, standalone training/evaluation pipeline, and skops-only artifact boundary are owner-approved. The durable training-job migration and owner-scoped submission/admission API are implemented locally and awaiting review; Celery worker execution and frontend integration remain in development.

---

## Project at a glance

| Area                       | Current state                                                                                                                                              |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Application foundation     | Backend, frontend, database migrations, worker services, and local Compose stack established                                                               |
| Accounts and sessions      | Registration, login, protected routes, session handling, CSRF protection, and account settings implemented                                                 |
| Dataset lifecycle          | CSV/XLS/XLSX upload, background ingestion, profiling, Parquet snapshots, preview, and confirmed deletion implemented                                       |
| Machine-learning workflows | 14-estimator catalog, train/evaluate pipeline, and safe artifact module approved; durable job submission/admission implemented locally and awaiting review |
| Deployment and inference   | Planned roadmap milestone                                                                                                                                  |

## Development timeline

The project is being delivered in reviewable phases. This timeline highlights the major milestones and current progression; checkpoint-level implementation evidence is tracked separately.

| Phase | Milestone                                | Status          |
| ----- | ---------------------------------------- | --------------- |
| 01    | Project foundation                       | **Complete**    |
| 02    | Accounts and sessions                    | **Complete**    |
| 03    | Dataset ingestion and lifecycle          | **Complete**    |
| 04    | Exploration and experiment preparation   | **Complete**    |
| 05    | Training, monitoring, and safe artifacts | **In progress** |
| 06    | Experiments and model registry           | On roadmap      |
| 07    | Deployments and inference API            | On roadmap      |
| 08    | Deferred framework decision              | On roadmap      |
| 09    | End-to-end MVP acceptance and hardening  | On roadmap      |

Each phase is broken into smaller checkpoints with implementation, verification, and review gates. See the [development roadmap](docs/development_roadmap.md) for the maintained project plan.

Phase 4 is complete, including the real-service preprocessing preview and live browser workflow. Phase 5's estimator catalog, framework-independent fit/evaluate pipeline, skops-only artifact module, and durable training-job admission API are owner-approved and pushed. The training dispatcher, isolated worker lifecycle, secure artifact publication, and owner-scoped monitoring/cancellation API are implemented and real-service verified locally; CP5 is awaiting owner review. The end-user training flow remains in CP6. Checkpoint scope is maintained in the [Phase 5 training plan](docs/phase-5-training-plan.md).

## What is implemented

| Capability               | Included today                                                                                                                      |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------- |
| User accounts            | Registration and login, Argon2id password hashing, server-side sessions, session revocation, and account settings                   |
| Browser security         | HttpOnly session cookies, session-bound CSRF protection, protected routes, and Redis-backed authentication throttling               |
| Dataset management       | Owner-scoped library, dataset details, rename, immutable versions, upload feedback, and storage quota visibility                    |
| File ingestion           | CSV, XLSX, and XLS validation and parsing on a dedicated worker; row and column limits are enforced                                 |
| Data inspection          | Column profiles, bounded previews, and Parquet snapshots; identifier text such as leading-zero values is preserved during ingestion |
| Dataset lifecycle safety | Deletion-impact review, explicit confirmation, stale-impact protection, retryable file cleanup, and orphan reconciliation           |
| Engineering safeguards   | Typed API contract, migrations, resource limits, automated checks, and isolated real-service integration tests                      |

The current dataset workflow is exercised through real PostgreSQL and Redis services, background workers, and a live Chromium browser test. The exact scope and verification record are maintained in [PROGRESS.md](PROGRESS.md).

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
    classDef roadmap fill:#282a31,stroke:#737b8b,color:#e6eaf0,stroke-dasharray:5 4
    class UI,API,DB,Redis,Files,Ingest active
    class Browser foundation
    class Train roadmap
```

The training worker is part of the isolated service topology; the end-user training workflow is a later roadmap milestone. The diagram distinguishes that boundary rather than implying that model training is already available.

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
