# ADR-0002: Inference in the API process, guardrails and API keys

- Status: Accepted, with the owner's additional requirements recorded below
- Implemented in: Phase 7
- Implementation status: P7-CP1 through P7-CP4 are complete, owner-approved and pushed. P7-CP3 final
  commit `556c6e7` passed all three jobs in GitHub Actions run #187; P7-CP4 final commit `f7a7483`
  passed all three jobs in run #200. P7-CP5 deployment frontend is implemented and locally verified,
  awaiting owner review; no CP5 commit or hosted CI run is claimed yet. The configuration groundwork
  (`INFERENCE_*`, `API_KEY_PEPPER`, `API_KEY_ROTATION_GRACE_HOURS` and
  `API_KEYS_MAX_PER_DEPLOYMENT`) and its validation already exist from the earlier project
  foundation. See [PROGRESS.md](../../PROGRESS.md) and the
  [Phase 7 deployment plan](../phase-7-deployment-plan.md).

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

**Timeouts.** A request passes through three phases, and each has its own deadline:

- Queue wait (`INFERENCE_QUEUE_WAIT_MS`, default 250) expires with `503` and `Retry-After`.
- Artifact load, on a cache miss only (`INFERENCE_LOAD_TIMEOUT_S`, default 10), expires with
  `504` and the code `artifact_load_timeout`.
- Prediction after a successful load (`INFERENCE_TIMEOUT_S`, default 5) expires with `504` and
  the code `prediction_timeout`.

The load deadline may exceed the prediction deadline. The longest a request can take is the
queue wait plus the prediction on a cache hit (5.25 s with the defaults), and the queue wait
plus the load plus the prediction on a miss (15.25 s). The settings expose both values as
`inference_max_warm_request_seconds` and `inference_max_cold_request_seconds`. A running Python
thread cannot be killed, so after a `504` the work keeps its slot until it finishes. Slots are
released on completion, never on timeout, so timed-out work cannot exceed the concurrency cap.
A load that times out keeps running, and later requests for the same artifact wait on that same
single-flight load. Hard CPU cancellation needs a process boundary, which is the trigger for a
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

- Format `mk_<prefix>_<secret>` with 256 random bits. Postgres stores the prefix and an
  HMAC-SHA-256 of the key, keyed with `API_KEY_PEPPER`. The stored value is never the secret
  and is never keyed with `SECRET_KEY`.
- The plaintext appears only in the create and rotate responses (`Cache-Control: no-store`) and
  is never stored or logged.
- Revocation takes effect on the next request, because the MVP has no auth cache.
- Rotation issues a successor, shows it once, and keeps the old key valid for
  `API_KEY_ROTATION_GRACE_HOURS` (default 24, 0 revokes immediately).
- `API_KEYS_MAX_PER_DEPLOYMENT` (default 5) counts active keys and keys still inside their
  grace period. Revoked keys and keys past their grace period do not count. A rotation with a
  grace period needs one free slot and returns `409` (`api_key_limit_reached`) when the
  deployment is at the limit. A rotation with grace 0 replaces the old key at once and never
  needs a free slot.
- `deployment_api_keys` has `label`, `expires_at` and `rotated_from_id` columns. Secret-free key
  lifecycle events (`created`, `revoked`, `rotated`) are persisted in
  `deployment_api_key_events`; the records contain identifiers and timestamps, never key tokens
  or digests.

**Secret rotation.**

- Changing `API_KEY_PEPPER` invalidates every API key. Only hashes are stored, and the MVP has
  no window in which two peppers are accepted, so all keys must be re-issued when the pepper
  has to change.
- Changing `SECRET_KEY` only invalidates open CSRF tokens
  ([ADR-0001](0001-browser-authentication-server-side-sessions.md)).
- The two secrets must differ. Length and placeholder checks do not prove that a secret is
  random.

## Consequences

- A heavy model can only degrade predictions, not the whole API, because of the gates and the
  cache budget. A hard timeout is not possible until inference runs in its own process.
- Each additional API process multiplies the cache budget.

## Verification

Phase 7 tests cover saturation (`503`), oversize (`413`), the two deadlines (`504`, with the
distinct codes `artifact_load_timeout` and `prediction_timeout`), cache eviction, immediate
revocation, rotation with grace, rotation at the key limit (`409`), and show-once behaviour. For
the key hashing, the deadline codes and the key limit, they must show that:

- the stored value is the HMAC-SHA-256 of the key keyed with `API_KEY_PEPPER`, and never the
  secret;
- changing `API_KEY_PEPPER` invalidates every API key, and changing `SECRET_KEY` does not;
- a slow artifact load returns `504` with `artifact_load_timeout`, and a slow prediction after a
  successful load returns `504` with `prediction_timeout`;
- a rotation with a grace period at `API_KEYS_MAX_PER_DEPLOYMENT` returns `409` with
  `api_key_limit_reached`, keys inside their grace period count toward the limit, and a rotation
  with grace 0 needs no free slot.

The CP1 tests cover the settings behind these rules: positive deadlines, independent deadlines,
the computed maximum durations and the separate rules for the two secrets.
