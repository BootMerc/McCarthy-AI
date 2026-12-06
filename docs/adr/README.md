# Architecture decision records

Each record states the context, the decision and its consequences. A record is **Accepted**
once the owner has approved it; all fourteen records below were approved with the final v3
architecture proposal. Accepted does not mean implemented: the "Implemented in" column names
the phase that implements the decision, and a record whose decision is not implemented yet says
so in an `Implementation status` line. [PROGRESS.md](../../PROGRESS.md) records what is
implemented and what has been verified. Changing an accepted decision (for example the artifact
allowlist or a default limit) amends its record in the same change.

| ADR | Decision | Implemented in |
|---|---|---|
| [0001](0001-browser-authentication-server-side-sessions.md) | Browser authentication with server-side sessions | Phase 2 |
| [0002](0002-inference-hosting-and-api-keys.md) | Inference in the API process, guardrails and API keys | Phase 7 |
| [0003](0003-ingest-and-training-workers.md) | Separate ingest and training workers, Parquet snapshots | Phases 1, 3, 5 |
| [0004](0004-artifact-format-skops.md) | skops artifacts with a fixed allowlist and a compatibility gate | Phases 1, 5 |
| [0005](0005-preprocessing-contract-and-matrix-format.md) | Preprocessing contract and dense/sparse matrix policy | Phases 4, 5 |
| [0006](0006-live-updates-by-polling.md) | Live updates by polling | Phase 5 |
| [0007](0007-scope-readings.md) | Scope readings: wizard, settings, email, validation split | Phases 2, 4 |
| [0008](0008-deletion-by-confirmed-cascade.md) | Deletion by confirmed cascade with file cleanup | Phases 3, 6 |
| [0009](0009-resource-limits-and-global-protection.md) | Resource limits and global protection | Phases 1 to 7 |
| [0010](0010-pytorch-and-hugging-face-deferred.md) | PyTorch and Hugging Face deferred to a Phase 8 checkpoint | Phase 8 |
| [0011](0011-development-and-verification-protocol.md) | Development and verification protocol | all phases |
| [0012](0012-toolchain-baseline.md) | Toolchain baseline | Phase 1 |
| [0013](0013-architecture-style.md) | Architecture style and records | all phases |
| [0014](0014-mvp-scope.md) | MVP scope | all phases |

## Evidence labels

- **Design evidence** is measured in a scratch sandbox while designing. It informs a decision
  and is not verification of this repository. The repository's own tests re-check it.
- **Verified** means a command was run in this repository and its output was seen
  ([ADR-0011](0011-development-and-verification-protocol.md)).
