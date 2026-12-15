# ADR-0012: Toolchain baseline

- Status: Accepted, with the owner's changes recorded below
- Implemented in: Phase 1

## Context

The stack must resolve and run together on Windows with Docker, and stay maintainable. The
owner changed the proposed defaults: Python 3.12 instead of 3.13, and uv for dependency and
environment management.

## Decision

**Backend and ML**
- Python 3.12 (`>=3.12,<3.13`, `.python-version` is `3.12`), managed with uv in a workspace
  with a shared lockfile: `backend/` (package `mccarthy_api`) and `ml_engine/` (package
  `mccarthy_ml`).
- FastAPI, Pydantic 2 with pydantic-settings, synchronous SQLAlchemy 2.1 with psycopg 3,
  Alembic, Celery 5.7, Redis, PostgreSQL 18, uvicorn.
- pandas 3, NumPy 2.5, scikit-learn 1.9, skops, python-calamine and pyarrow (added with the
  phase that uses them). XGBoost is an optional extra.
- Quality tools: Ruff (lint and format), mypy in strict mode with the Pydantic plugin, pytest.

**Frontend (from CP4)**
- Node 24 LTS (the minimum is 22.22), React 19, Vite 8, Tailwind 4 with shadcn/ui (Radix
  primitives), React Router 8 in Data Mode as a single-page app, and TanStack Query 5.
- TypeScript is pinned to 5.9. Although TypeScript 6.0 is available, the selected
  `openapi-typescript` 7.x generator declares a TypeScript `^5.x` peer range. The frontend keeps
  the supported compiler/tooling combination rather than forcing an unsupported peer override.
- The API client uses `openapi-typescript` to generate types from the FastAPI app factory's
  OpenAPI document and `openapi-fetch` for typed requests. A drift check compares generated types
  with the current backend source, without requiring a running API container.
- Recharts for most charts. Plotly (the cartesian partial bundle, lazy-loaded) only for the
  correlation heatmap and box plots.
- Vitest, Testing Library and MSW for unit tests, and Playwright for the end-to-end test.

**Version policy.** Lockfiles (`uv.lock`, `package-lock.json`) are committed, and the lockfile
is the actual pin. Lower bounds in the project files state the minimum supported versions. For
runtime dependencies they equal the versions the design was checked against. Development tools
(Ruff, mypy, pytest) have looser minimums, so only the lockfile fixes their versions.

## Consequences

- NumPy 2.5 and XGBoost 3.4 already require Python 3.12 or newer, so 3.12 is the floor of the
  current ML stack, and a later upgrade may require 3.13.
- The synchronous database layer is shared by the API and the workers, and the ML code is
  synchronous as well.

## Verification

CP1 resolves the Python workspace with `uv sync --all-packages` on the owner's machine and records
the resolved versions from `uv.lock`. CP4 pins frontend dependencies in
`frontend/package-lock.json`, checks generated OpenAPI types against the FastAPI app-factory schema,
and runs frontend typecheck, lint, unit tests and production build.
