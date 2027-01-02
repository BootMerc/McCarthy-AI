# Phase 8 — P8-CP4 beta release gate and automation

## Objective

Prepare the repository to produce the first public self-hosted beta, `v0.9.0-beta`, from an
explicitly reviewed Git tag. The checkpoint establishes one release version across the Python
workspace, FastAPI metadata and frontend, verifies the tag before publication, reruns the complete
CI workflow, and creates a GitHub prerelease with generated release notes. It does not publish a
container image or require a paid registry or hosting service.

## Release version contract

- `VERSION` is the canonical SemVer release string. The initial beta value is `0.9.0-beta`.
- The root, backend and ML workspace distributions use the equivalent PEP 440 version `0.9.0b0`.
- The frontend `package.json` and root `package-lock.json` metadata use `0.9.0-beta`.
- FastAPI's OpenAPI metadata uses `mccarthy_api._version.__version__`, which must equal `VERSION`.
- The validator checks all three workspace entries in `uv.lock`; `uv lock --check` separately checks
  that the lock remains consistent with the project manifests.
- A release tag must be exactly `v` plus the canonical `VERSION`. A mismatch fails before the release
  workflow can publish anything.

The validator accepts stable versions and the `alpha`, `beta` and `rc` prerelease labels, optionally
with a numeric prerelease serial. It maps these prerelease forms into their PEP 440 equivalents for
the Python distribution metadata.

## Automated release flow

1. A maintainer reviews the release candidate and explicitly creates and pushes the matching tag.
2. `.github/workflows/release.yml` verifies that the tagged commit is reachable from protected
   `main`, then validates the tag and all version manifests.
3. The workflow calls the same reusable `.github/workflows/ci.yml` used for pull requests and branch
   pushes. Backend quality, frontend quality and Compose integration must all pass.
4. Only after both validation and full CI succeed does the workflow create a GitHub Release using
   GitHub-generated notes. A tag containing a prerelease suffix is marked as a prerelease.
5. GitHub provides the source archive for the tag. Operators continue to build the application
   locally with Docker Compose; this checkpoint does not publish images to a registry.

The release workflow uses the built-in GitHub token with `contents: write` only in the final publish
job. Validation and CI receive read-only repository permissions. The `v*` tag filter is only a
trigger; the strict version check is the actual publication gate.

## Verification and exit criteria

- The version validator passes for the checked-out source and for the exact expected tag.
- A deliberately mismatched tag is rejected.
- The Python workspace lock check and all existing backend, frontend, browser and Compose CI checks
  pass through the reusable CI workflow.
- Workflow and release configuration formatting checks pass.
- A release workflow run cannot reach the publish job unless tag validation and every CI job pass.
- Release automation is tested by workflow execution on a release candidate tag only after owner
  approval. The tag and public release are not created as part of ordinary checkpoint development.
- The repository's license, contribution, security, history-audit, backup/restore and upgrade
  documentation remain part of the beta readiness review.

## Out of scope

- Creating or pushing `v0.9.0-beta` before explicit release approval.
- Publishing Docker/OCI images or requiring GHCR, Vercel, Render or another hosted service.
- Adding PyTorch or Hugging Face dependencies before the deferred ML framework decision is made.
- Declaring the application stable; `v1.0.0` remains the Phase 9 release gate.
