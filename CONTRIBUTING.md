# Contributing to McCarthy AI

Thank you for considering a contribution. McCarthy AI is a self-hosted machine-learning workspace
for dataset management, experiment preparation, training, model registration and deployment. This
guide explains how to propose changes that are safe to review and maintain.

## Before starting

- Check the [development roadmap](docs/development_roadmap.md), relevant phase plan and accepted
  [architecture decision records](docs/adr/README.md) before changing an existing contract.
- For a substantial feature, security-sensitive change, schema change or architectural change,
  open an issue or discussion first so scope and acceptance criteria can be agreed.
- Keep pull requests focused. Avoid unrelated formatting, dependency upgrades or generated-file
  churn in the same change.
- Do not submit private datasets, credentials, tokens, `.env` files, model artifacts or other
  private/user data. Use synthetic fixtures in tests.

## Development environment

The supported development baseline is Python 3.12, Node.js 24, `uv`, npm and Docker Compose.
The normal self-hosted application can be run with Docker Compose; contributors also need the
Python and Node toolchains to run the quality gates.

1. Fork the repository and clone your fork.
2. Create a focused branch from `main`, for example `fix/upload-validation` or
   `feat/model-export-metadata`.
3. Create a local environment from `.env.example` and set distinct, randomly generated secrets.
   Keep `.env` private and never commit it.
4. Install the locked dependencies:

    ```powershell
    uv sync --locked --all-packages
    Push-Location frontend
    npm ci
    Pop-Location
    ```

5. Make and test your change before opening a pull request.

## Verification

Run the repository's standard quality gate from the root:

```powershell
.\scripts\verify.ps1 -SkipE2E
```

When the required browser setup is available, also run:

```powershell
Push-Location frontend
npm run test:e2e
Pop-Location
```

For changes involving PostgreSQL, Redis, workers, migrations, shared storage or the production
frontend proxy, run the isolated real-service stack test:

```powershell
.\scripts\stack-smoke.ps1
```

The stack-smoke script creates a disposable Compose project. Do not replace its isolated project
name or cleanup checks with commands that target a developer's normal Compose volumes.

Include the commands you ran and their results in the pull request. Clearly identify checks that
could not be run and why. Do not describe a test as passing unless it completed successfully.

## Change expectations

- Preserve the package boundary: `ml_engine/` must remain independent of FastAPI, SQLAlchemy,
  Celery and Redis.
- Use database migrations for schema changes. Test upgrade and downgrade behavior against a
  disposable database and preserve existing owner data.
- Maintain owner-scoped authorization, session/CSRF behavior, bounded resource use, artifact
  verification and confirmed-deletion guarantees.
- Do not introduce pickle/joblib-based model persistence. The accepted model artifact boundary is
  documented in [ADR-0004](docs/adr/0004-artifact-format-skops.md).
- Add or update tests for behavior changes and update the relevant documentation and
  [PROGRESS.md](PROGRESS.md) when a checkpoint's implementation or verification status changes.
- Record a new or changed architectural contract in an ADR before implementing it.
- Keep dependencies necessary, pinned through the existing lockfiles and compatible with the
  project's supported Python/Node versions. Explain new runtime dependencies in the pull request.

## Pull requests

1. Push your branch to your fork and open a pull request against `BootMerc/McCarthy-AI:main`.
2. Describe the problem, the change, relevant design decisions and user-visible effects.
3. Link related issues and include migration, security, data-retention or compatibility notes where
   relevant.
4. List the exact verification commands and results. Include screenshots only when they help
   explain a UI change; never include private data or secrets.
5. Respond to review feedback and keep the pull request focused until it is ready to merge.

The `main` branch is intended to accept changes through pull requests, with the repository's
required CI checks passing and review conversations resolved. Maintainers may request changes or
close contributions that do not meet the project scope, security expectations or Code of Conduct.

## Commits and licensing

Use clear, imperative commit messages. A conventional prefix such as `feat:`, `fix:`, `test:`,
`docs:` or `chore:` is welcome. Prefer small commits that each represent one logical change.

By intentionally submitting a contribution for inclusion, you agree that it is submitted under
the [Apache License, Version 2.0](LICENSE), as described in Section 5 of that license. No separate
contributor license agreement is currently required. Make sure you have the right to submit the
contribution and identify any third-party code or assets and their licenses.

## Reporting security issues

Do not report vulnerabilities in public issues or pull requests. Follow the private process in
[SECURITY.md](SECURITY.md).
