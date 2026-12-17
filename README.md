# McCarthy AI

**From Data to Intelligence.** A custom AI model training and deployment platform: upload a
dataset, explore and prepare it, configure and train a model, evaluate it, register it and
deploy it behind an inference API.

## Status

Phase 1 (project foundation), checkpoint CP5 is in progress. CP1–CP4 are complete. CP5 adds CI,
repeatable local verification, an isolated stack smoke test and architecture, roadmap and security
documentation. A workflow definition is not verified until its hosted GitHub Actions run is seen.
No Phase 2 product features are implied by this checkpoint. [PROGRESS.md](PROGRESS.md) is the
source of truth for what is written and what has been verified.

## Repository layout

```text
.
|-- backend/                FastAPI API and Celery workers (Python package `mccarthy_api`)
|   |-- Dockerfile          shared Linux image for API and workers
|   |-- mccarthy_api/       API, core services and Celery tasks
|   |-- migrations/         Alembic configuration and revisions
|   `-- tests/              unit and service integration tests
|-- ml_engine/              pure-Python ML engine (package `mccarthy_ml`), no web-stack imports
|   |-- src/mccarthy_ml/
|   `-- tests/
|-- frontend/               React SPA (Vite, TypeScript, Tailwind, shadcn/ui)
|-- compose.yaml            PostgreSQL, Redis, migration, API and worker services
|-- .dockerignore            excludes local secrets, environments and runtime data
|-- .github/workflows/      GitHub Actions CI
|-- scripts/                 local verification and isolated stack smoke checks
|-- docs/                    architecture, roadmap, security and decision records
|   `-- adr/                 architecture decision records, ADR-0001 to ADR-0014
|-- .env.example            every configurable setting and its default
|-- PROGRESS.md             completed work, evidence and next steps
`-- pyproject.toml          uv workspace root and tool configuration
```

## Prerequisites (Windows, PowerShell)

- Git
- [uv](https://docs.astral.sh/uv/), which installs and manages Python 3.12 and the virtual
  environment
- Docker Desktop (needed from CP2)
- A local `.env` copied from `.env.example` (required by Compose)
- Node.js 24 LTS (needed from CP4)

## Setup and checks

```powershell
uv sync --all-packages        # creates .venv and uv.lock
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q
```

The checks need no `.env` file: the tests supply every required setting themselves.

For the full local quality gate, first create `.env` as described below and install frontend
dependencies with `npm ci` from `frontend/`. Then run from the repository root:

```powershell
.\scripts\verify.ps1
```

Use `-SkipE2E` to omit the Playwright browser test when Chromium is not installed. This script
does not start or remove containers; it only validates the Compose configuration.

## Configuration

Copy `.env.example` to `.env` and adjust it. Generate distinct values for `SECRET_KEY` and
`API_KEY_PEPPER`, and a unique URL-safe value for `POSTGRES_PASSWORD`, using
`uv run python -c "import secrets; print(secrets.token_urlsafe(32))"`. Put the PostgreSQL
password in both `POSTGRES_PASSWORD` and `DATABASE_URL`. `APP_ENV`, `DATABASE_URL` and
`REDIS_URL` are required. Never commit `.env` or paste its contents into issue reports.
Every limit is an environment variable ([ADR-0009](docs/adr/0009-resource-limits-and-global-protection.md)).
Settings are validated the first time they are loaded with `get_settings()`. The API and Celery
workers load them at startup, so invalid or inconsistent values stop those processes from starting.
Sizes ending in `_MB` are mebibytes (MiB), and Docker memory strings use binary units.

Compose passes the `.env` settings to the backend containers and overrides the database and
Redis URLs with the internal service names `postgres` and `redis`. The API is published only on
`127.0.0.1:8000`; uploaded files and worker-visible data share the `storage_data` volume.

## Run the backend stack

```powershell
docker compose up -d --build
docker compose ps
```

The migration service must complete successfully before the API and either worker start. The
`worker-ingest` and `worker-train` services consume only their respective queues.

To test migrations, API readiness and both real worker queues in a separate disposable project:

```powershell
.\scripts\stack-smoke.ps1
```

The smoke script requires Docker Compose 2.24.4 or newer and the local `.env`. It refuses to run
while the regular Compose project is active, uses temporary loopback ports and reduced memory
limits, and never targets the regular project's volumes. At the end, type the exact generated
smoke project name to remove only that project's containers, network and volumes. Declining
cleanup leaves the isolated stack running and prints the precise cleanup command.

## Run the frontend

With the backend stack running, open a second PowerShell window:

```powershell
Set-Location C:\Dev\mccarthy-ai\frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` requests to the local FastAPI service at
`http://127.0.0.1:8000`. The frontend uses React Router Data Mode, TanStack Query and a typed
`openapi-fetch` client. Regenerate or check API types from the FastAPI app factory with:

```powershell
npm run api:types
npm run api:types:check
```

Run frontend checks from `frontend/`:

```powershell
npm run lint
npm run typecheck
npm test
npm run build
npm run test:e2e
```

## Documentation

- [docs/architecture.md](docs/architecture.md): current service and package architecture.
- [docs/development_roadmap.md](docs/development_roadmap.md): phases, scope and acceptance gates.
- [docs/security.md](docs/security.md): implemented controls, planned controls and production gaps.
- [docs/adr/](docs/adr/README.md): the decisions behind the architecture.
- [PROGRESS.md](PROGRESS.md): completed work, evidence and what comes next.

## Working agreement

Development proceeds one checkpoint at a time. An item counts as **verified** only when its
command was run and the output was seen
([ADR-0011](docs/adr/0011-development-and-verification-protocol.md)).
