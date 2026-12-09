# McCarthy AI

**From Data to Intelligence.** A custom AI model training and deployment platform: upload a
dataset, explore and prepare it, configure and train a model, evaluate it, register it and
deploy it behind an inference API.

## Status

Phase 1 (project foundation), checkpoint CP2: backend core and database. The FastAPI application,
observability, synchronous database layer, Alembic baseline, and PostgreSQL/Redis Compose services
are implemented. CP3 adds the backend image and workers; CP4 adds the frontend. [PROGRESS.md](PROGRESS.md)
is the source of truth for what is written and what has been verified.

## Repository layout

```text
.
|-- backend/                FastAPI API and Celery workers (Python package `mccarthy_api`)
|   |-- mccarthy_api/core/  settings and limits (errors and logging arrive in CP2)
|   `-- tests/unit/
|-- ml_engine/              pure-Python ML engine (package `mccarthy_ml`), no web-stack imports
|   |-- src/mccarthy_ml/
|   `-- tests/
|-- docs/adr/               architecture decision records, ADR-0001 to ADR-0014
|-- .env.example            every configurable setting and its default
|-- PROGRESS.md             completed work, evidence and next steps
`-- pyproject.toml          uv workspace root and tool configuration
```

## Prerequisites (Windows, PowerShell)

- Git
- [uv](https://docs.astral.sh/uv/), which installs and manages Python 3.12 and the virtual
  environment
- Docker Desktop (needed from CP2)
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

## Configuration

Copy `.env.example` to `.env` and adjust it. `APP_ENV`, `DATABASE_URL` and `REDIS_URL` are
required, and `.env.example` supplies development values for them. Every limit is an
environment variable ([ADR-0009](docs/adr/0009-resource-limits-and-global-protection.md)).
Settings are validated the first time they are loaded with `get_settings()`. From CP2 the API
loads them at startup, so invalid or inconsistent values stop it before it serves requests.
Sizes ending in `_MB` are mebibytes (MiB), and Docker memory strings use binary units.

## Documentation

- [docs/adr/](docs/adr/README.md): the decisions behind the architecture.
- [PROGRESS.md](PROGRESS.md): completed work, evidence and what comes next.

## Working agreement

Development proceeds one checkpoint at a time. An item counts as **verified** only when its
command was run and the output was seen
([ADR-0011](docs/adr/0011-development-and-verification-protocol.md)).
