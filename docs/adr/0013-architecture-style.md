# ADR-0013: Architecture style and records

- Status: Accepted, with the owner's requirement recorded below
- Applies to: all phases

## Context

The owner wants a modular architecture without unnecessary abstraction or premature
optimization, for a platform that is genuinely usable and not a demonstration of technologies.

## Decision

- **Modular monolith.** One backend codebase runs as two roles from one image: the API and the
  Celery workers.
- **Package names.** The backend package is `mccarthy_api` and the ML engine is `mccarthy_ml`.
  A generic top-level `app` was rejected because it pollutes the shared import namespace.
  Alembic scripts and configuration live in `backend/migrations/`, and no project directory is
  named `alembic`, so it cannot shadow or confuse resolution of the library.
- **Standalone ML engine.** `mccarthy_ml` is a separate package that never imports FastAPI,
  SQLAlchemy, Celery or Redis. The backend depends on it, never the reverse. A boundary test
  enforces this.
- **Services layer.** Business logic and ownership checks live in services shared by the API and
  the workers. There is no repository layer.
- **Ownership.** Every query is scoped to the owner in the service layer. Foreign IDs return
  `404`, not `403`.
- **Provisional abstractions.** `ArtifactStore` is a small protocol with one local
  implementation and no S3 code. The framework adapter is a small protocol with a plain
  registry and one implementation until Phase 8.
- **Algorithm catalog.** Each algorithm declares its hyperparameters, compatibility rules and
  capabilities as data. The UI renders forms from the catalog, limited to the schema features
  in use.
- **Deferred until measured:** a separate inference service, a scheduler, async database
  access, result caching, S3 storage and performance tuning.
- **Records.** Decisions are recorded as ADRs. `PROGRESS.md` holds completed work, evidence and
  next steps. Documentation files are created when they hold real content, never as empty
  placeholders.

## Consequences

- Some code is written twice if an abstraction proves wrong. That is cheaper than carrying
  abstractions that were never needed.
- Every abstraction has a named reason: a requirement or a failure mode seen today.

## Verification

The boundary test runs from CP1. The remaining rules are checked in review at each checkpoint.
