# ADR-0009: Resource limits and global protection

- Status: Accepted, with the owner's additional requirements recorded below
- Implemented in: Phase 1 (settings and validation), Phases 2 to 7 (enforcement)

## Context

The platform runs on a developer machine with limited memory and must stay usable under bad
input. The owner requires per-user limits and global protection (worker concurrency, memory
and queue capacity), additional dataset protection, memory estimation before transformed data
is materialized, clear errors when a limit is exceeded, and that every limit stays
configurable through environment variables.

## Decision

Every limit is an environment variable read by `backend/mccarthy_api/core/settings.py`. The
defaults are listed in `.env.example`, and tests keep that file complete and equal to the
defaults. `APP_ENV`, `DATABASE_URL` and `REDIS_URL` are required and have no defaults. Settings
are validated the first time they are loaded with `get_settings()`, and the API loads them at
startup from CP2, so inconsistent settings refuse to boot. Field errors (types and ranges) are
reported together by Pydantic. The cross-field rules run only when every field is valid, and
are then reported together, so a configuration with both kinds of problem shows the field
errors first.

**Units.** `*_MB` means mebibytes (MiB, 1,048,576 bytes). The Docker suffixes `k`, `m` and `g`
mean KiB, MiB and GiB. The names keep `MB` for brevity.

| Area | Variables (defaults) | Enforced at |
|---|---|---|
| Upload and dataset size | `MAX_UPLOAD_MB` (50), `MAX_DATASET_ROWS` (1,000,000), `MAX_DATASET_COLUMNS` (1,000) | upload stream (`413`), ingest |
| Dataset protection | `MAX_CATEGORIES_PER_FEATURE` (100), `MAX_GENERATED_FEATURES` (5,000), `MEMORY_SAFETY_FACTOR` (3) | experiment preview and run submission (`422`), re-checked in the worker |
| Training | `TRAINING_TIME_LIMIT_S` (1800), `MAX_RUNNING_JOBS_PER_USER` (1), `TRAIN_N_JOBS` (2) | Celery time limits, job claim |
| Queue capacity | `MAX_QUEUED_JOBS_PER_USER` (3), `MAX_QUEUED_TRAINING_JOBS` (20), `MAX_QUEUED_INGEST_JOBS` (20) | submit time, counted in Postgres, `429 queue_full` with `Retry-After` |
| Worker concurrency | `TRAIN_WORKER_CONCURRENCY` (1), `INGEST_WORKER_CONCURRENCY` (2) | worker start options |
| Memory budgets | `TRAIN_MEMORY_BUDGET_MB` (2560), `INGEST_MEMORY_BUDGET_MB` (1024) | estimate before queueing, rejected with the estimate in the message |
| Container limits | `TRAIN_WORKER_MEM_LIMIT` (4g), `INGEST_WORKER_MEM_LIMIT` (1536m), `API_MEM_LIMIT` (1g) | Docker Compose `mem_limit` (CP3) |
| Storage | `STORAGE_MIN_FREE_MB` (1024), `USER_STORAGE_QUOTA_MB` (2048) | uploads and artifact writes |
| Inference | `INFERENCE_*` | see [ADR-0002](0002-inference-hosting-and-api-keys.md) |
| Keys and logs | `API_KEY_ROTATION_GRACE_HOURS` (24), `API_KEYS_MAX_PER_DEPLOYMENT` (5), `PREDICTION_LOG_RETENTION_DAYS` (30) | key service, startup and CLI pruning |

**Cross-field rules** run once every field is valid, and their violations are reported
together:
- Each memory budget (training, ingest, and the inference cache against the API limit) may use
  at most 80% of its container limit, which leaves 20% headroom. Exactly 80% is allowed. Above
  80% is rejected, and so is a budget equal to the limit.
- The per-deployment inference concurrency may not exceed the global value.
- `MAX_GENERATED_FEATURES` may not be below `MAX_CATEGORIES_PER_FEATURE`.
- The per-user queue limit may not exceed the global one.
- The idle session timeout may not exceed the absolute one.
- `SECRET_KEY` and `API_KEY_PEPPER` must differ. In production neither may be its placeholder,
  both need at least 32 characters, and cookies must be secure. These checks are guard rails:
  length and placeholder checks do not prove that a secret is cryptographically random.
- The two inference deadlines (`INFERENCE_LOAD_TIMEOUT_S` and `INFERENCE_TIMEOUT_S`) are
  deliberately not related by any rule ([ADR-0002](0002-inference-hosting-and-api-keys.md)).

**Category and feature limits.** `MAX_CATEGORIES_PER_FEATURE` applies to every categorical
feature, one-hot or ordinal. If the user groups rare categories (keep the top N), N must be
within the limit and counts as the effective cardinality. `MAX_GENERATED_FEATURES` is counted
after encoding.

**Memory estimate before materializing.** Cardinalities come from the training split only.
Width is the numeric columns plus, for each one-hot column, the smaller of its cardinality and
the grouping limit, and one column for each ordinal feature. Dense bytes are rows x width x 8.
Sparse CSR bytes are rows x (numeric + categorical columns) x 12 + (rows + 1) x 4. The estimate
is multiplied by `MEMORY_SAFETY_FACTOR` and compared with the budget. The estimate is a
heuristic. The container limit is the real backstop, and an out-of-memory kill appears as
`worker_lost` through the stale heartbeat.

**Errors** are `422` responses from experiment preview and run submission, before anything is
queued, with a stable code and remedies in the body: `too_many_categories`,
`too_many_features` and `memory_estimate_exceeded`.

**Visibility.** `GET /system/limits` exposes the non-secret effective values, so the UI never
hardcodes them. Redis uses `noeviction`, so a full broker fails loudly.

**Sizing for the development machine.** Docker Desktop reports 8 CPUs and 10,429,353,984 bytes
(about 9.7 GiB), as given by the owner. The default container limits (training 4g, ingest
1536m, API 1g, plus database 1g, cache 256m and frontend 768m from CP2 to CP4) sum to about
8.5 GiB and leave about 1.2 GiB of headroom. All of them stay configurable. The default budgets
use 62.5%, 66.7% and 25% of their limits.

## Consequences

- Defaults are starting values and are tuned after measuring real workloads.
- A limit can be raised without a code change, but only within the cross-field rules.

## Design evidence (scratch sandbox, Python 3.12.3, not repository verification)

For one-hot output the estimate equalled the actual size exactly in both formats on three real
datasets (42 features, 191,184 bytes dense and 77,388 bytes sparse for Breast Cancer). With
rare-category grouping it was a conservative upper bound.

## Verification

The CP1 tests cover: the defaults; every integer limit's environment override; rejection of
non-positive values; the 80% memory rule at exactly 80%, just above it and at 100%; the other
cross-field rules; the required `APP_ENV`; the secret rules; and the `.env.example` sync. The
estimates and errors are verified in Phases 4 and 5.
