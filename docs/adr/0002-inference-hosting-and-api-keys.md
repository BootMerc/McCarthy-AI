# ADR-0002: Inference in the API process, guardrails and API keys

- Status: Accepted, with the owner's additional requirements recorded below
- Implemented in: Phase 7

## Context

Deployed models are served over HTTP. A separate inference service adds a container and a
network hop that the MVP does not need, but running predictions inside the API process needs
explicit protection against overload, oversized requests, runaway computations and unbounded
memory use.

## Decision

Predictions are served from the main API process by an isolated router that imports only the
inference module and an artifact cache, never training code. The router can be moved into its
own service later without changes.

**Concurrency.** Predictions pass a bounded gate: `INFERENCE_MAX_CONCURRENCY` (default 4)
overall and `INFERENCE_MAX_CONCURRENCY_PER_DEPLOYMENT` (default 2). A request that cannot get a
slot within `INFERENCE_QUEUE_WAIT_MS` (default 250) receives `503` with `Retry-After`.

**Request size.** `INFERENCE_MAX_BODY_BYTES` (default 65536) is enforced before JSON parsing
and returns `413`. Unknown or missing fields return `422`. Strings are capped at
`INFERENCE_MAX_STRING_LEN` (default 256). The MVP accepts a single record, not batches.

**Timeouts.** There are three: queue wait (above), artifact load (`INFERENCE_LOAD_TIMEOUT_S`,
default 10) and response deadline (`INFERENCE_TIMEOUT_S`, default 5, returns `504`). A running
Python thread cannot be killed, so after a `504` the computation keeps its slot until it
finishes. Slots are released on completion, never on timeout, so timed-out work cannot exceed
the concurrency cap. Hard CPU cancellation needs a process boundary, which is the trigger for a
separate inference service. That service is not part of the MVP.

**Artifact cache.** An LRU cache keyed by model version and artifact SHA-256, bounded by entry
count (`INFERENCE_CACHE_MAX_MODELS`, default 8) and estimated memory (`INFERENCE_CACHE_MAX_MB`,
default 256, estimated as artifact size times `INFERENCE_CACHE_SIZE_FACTOR`, default 3). Loads
are single-flight. Hash and library versions are verified once per load
([ADR-0004](0004-artifact-format-skops.md)). Entries are evicted on deactivation, deletion and
key revocation. A model that cannot fit the budget is refused at deployment time. A deployment
becomes active only after a load plus a self-check prediction on an example derived from the
feature schema, never from a real data row. The MVP runs one API process, so budgets are per
process.

**API keys.**
- Format `mk_<prefix>_<secret>` with 256 random bits. Postgres stores the prefix and a keyed
  SHA-256 hash (keyed with `SECRET_KEY`), never the secret.
- The plaintext appears only in the create and rotate responses (`Cache-Control: no-store`) and
  is never stored or logged.
- Revocation takes effect on the next request, because the MVP has no auth cache.
- Rotation issues a successor, shows it once, and keeps the old key valid for
  `API_KEY_ROTATION_GRACE_HOURS` (default 24, 0 revokes immediately).
  `API_KEYS_MAX_PER_DEPLOYMENT` defaults to 5.
- `deployment_api_keys` has `label`, `expires_at` and `rotated_from_id` columns. Key events go
  to the activity log without secrets.

## Consequences

- A heavy model can only degrade predictions, not the whole API, because of the gates and the
  cache budget. A hard timeout is not possible until inference runs in its own process.
- Each additional API process multiplies the cache budget.

## Verification

Phase 7 tests cover saturation (`503`), oversize (`413`), the deadline (`504`), cache eviction,
immediate revocation, rotation with grace, and show-once behaviour. Settings validation of the
limits is covered by the CP1 tests.
