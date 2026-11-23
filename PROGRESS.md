# PROGRESS

- Current phase: Phase 1, project foundation
- Current checkpoint: CP1, repository baseline and toolchain. Files are written and the
  owner's verification run is pending.
- Last checkpoint reviewed: CP0 (approved by the owner)

## Evidence states

| State | Meaning |
|---|---|
| written | The file exists. No command has been run for it. |
| verified | The command, its exit status and its output were seen. |
| failed | The output was seen and did not pass. |
| reported | The owner states that it passed. The output was not shown to the assistant. |
| not run | Nothing has been done yet. |

## Phase 1 checkpoints

| Checkpoint | Scope | State |
|---|---|---|
| CP0 | Read-only preflight | reported: approved by the owner after their own run, output not shown to the assistant. Exception recorded: Docker memory (see Known issues). |
| CP1 | Repository baseline and toolchain | written, verification pending |
| CP2 | Backend core and database | not run |
| CP3 | Containers and workers | not run |
| CP4 | Frontend skeleton | not run |
| CP5 | CI, remaining docs and Phase 1 exit | not run |

## Completed (written, not yet verified)

Repository foundation
- `.gitignore`, `.gitattributes`, `.editorconfig`, `.python-version` (3.12)
- `.env.example` with every setting and its default
- `README.md`

Workspace and tooling
- `pyproject.toml`: uv workspace root, Ruff, mypy, pytest, and the ban on pickle-family
  imports (ADR-0004)
- `backend/pyproject.toml` and `ml_engine/pyproject.toml`

Backend
- `backend/app/core/settings.py`: every limit, startup validation and `parse_memory_mb`
- `backend/tests/unit/test_settings.py` and `backend/tests/unit/test_banned_imports.py`

ML engine
- `ml_engine/src/mccarthy_ml/` (`__init__.py`, `py.typed`)
- `ml_engine/tests/test_boundary.py`

Documentation
- `docs/adr/README.md` and ADR-0001 to ADR-0014

## Current

- Waiting for the owner to run the CP1 verification commands below and share the output.

## Remaining in Phase 1

- CP2: FastAPI app factory, error envelope, request IDs, JSON logging, health endpoints,
  database session, Alembic baseline, Compose with Postgres and Redis (AOF, `noeviction`), and
  tests against real Postgres and Redis.
- CP3: backend Dockerfile, Celery with the `ingest` and `training` queues, smoke tasks, the
  full Compose stack (migrate, api, worker-ingest, worker-train) and memory limits.
- CP4: frontend skeleton (Vite, React, TypeScript 5.9, Tailwind, shadcn/ui), typed API client,
  OpenAPI drift check and tests.
- CP5: GitHub Actions CI, `scripts/verify.ps1` and `scripts/stack-smoke.ps1` (with the
  destructive-cleanup safeguards), `docs/architecture.md`, `docs/development_roadmap.md`,
  `docs/security.md` and the Phase 1 exit checks.

## Known issues and risks

- The Git repository is on `master`, not `main`. It has no commits and no remote. Renaming
  before the first commit (`git branch -M main`) is the owner's choice.
- Docker memory: the owner raised it to about 9.7 GiB (see the facts table below). Container
  defaults are sized to fit with about 1.2 GiB of headroom and stay configurable (ADR-0009).
- The reference image is optional and will be provided before frontend visual work.
- The Filesystem connector was intermittent while CP1 was written, so CP1 was written over
  several sessions. Only files confirmed by the connector are listed above.

## Architectural decisions

ADR-0001 to ADR-0014 are in `docs/adr/README.md`, all Accepted. CP1 puts these into practice:
ADR-0004 (the pickle-family import ban), ADR-0009 (settings, limits and `.env.example`),
ADR-0011 (this file and its evidence states), ADR-0012 (toolchain) and ADR-0013 (the
workspace structure and the ML engine boundary test).

## Testing results

No command has been run for CP1 yet. Results will be recorded here with the command, the
environment, the exit status and the date.

Facts provided by the owner

| Fact | Value | State |
|---|---|---|
| Docker VM capacity | `CPUs=8 Memory=10429353984 bytes` | reported: the output was given by the owner, the command line was not shown |

## Sandbox pre-flight (not verification)

Before the CP1 files were written to the repository, the assistant ran the planned files
through uv, Ruff, mypy and pytest in its own Linux sandbox (Python 3.12.3). 158 tests passed
there. This does not count as verification of the repository: only the owner's PowerShell run
does. The result is kept so that a failure on the owner's machine can be compared with it.

## Design evidence (not verification)

Measured in the same sandbox while designing. The repository's own tests must re-check each
item.

- skops: 497 pipelines across all 14 algorithms, 494 round-tripped with identical predictions,
  3 scikit-learn fit errors (liblinear on multiclass) and no serialization failures. 110
  sparse-trained pipelines also round-tripped (ADR-0004).
- Sparse input: 110 of 122 option and dataset combinations were accepted and 12 raised errors
  (ADR-0005).
- Memory estimate: exact for one-hot output and an upper bound with rare-category grouping
  (ADR-0009).
- Excel: python-calamine took 1.2 s against 5.9 s for openpyxl on a one-million-cell workbook
  (ADR-0003).
- CSV: default type inference turns `01234` into 1234 (ADR-0003).

## Verification commands (CP1)

Run from `C:\Dev\mccarthy-ai` in PowerShell. Paste the output; do not save it inside the
project.

```powershell
function Run { param([string]$c) Write-Host "`n> $c"; Invoke-Expression $c; Write-Host "exit=$LASTEXITCODE" }
Run "git status --short"
Run "uv sync --all-packages"
Run "uv run python --version"
Run "uv run ruff check ."
Run "uv run ruff format --check ."
Run "uv run mypy"
Run "uv run pytest -q"
Run "git check-ignore -v .env .venv"
Select-String -Path uv.lock -Pattern '^name = "(fastapi|sqlalchemy|pandas|numpy|scikit-learn|skops|celery)"' -Context 0,1
```

Pass criteria
- Every command exits 0.
- `uv run python --version` reports Python 3.12.
- Ruff, Ruff format and mypy report no problems.
- pytest passes. The sandbox pre-flight ran 158 tests, so a similar count is expected.
- `git check-ignore -v` names a `.gitignore` rule for each of `.env` and `.venv`.
- The `uv.lock` excerpt shows the versions resolved on this machine. Record them here.
