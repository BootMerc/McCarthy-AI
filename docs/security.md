# Security

This is a development-stage security baseline, not a production security certification. Phase 2
implements browser authentication and account settings. Phase 3 CP1/CP2/CP3 implement dataset
persistence, a bounded owner-scoped raw-upload API, defensive ingestion, Parquet snapshots and
worker recovery. CP4 adds the dataset library and bounded Parquet preview. CP5 adds the dataset
deletion-impact, confirmed cascade, retryable file purge and orphan reconciliation paths. CP6 now
has real-service evidence for browser upload/preview/confirmed deletion and worker-consumed storage
purges; the owner approved it and it was pushed as `ee4efe4`. Its isolated test resources were
removed and verified. CP5 hosted CI was corrected by workflow-only follow-up `feb6bdd`, and run #16
passed all three jobs; CP6 hosted run #17 was queued at the time of this update. Model artifacts and
inference controls arrive in their assigned phases. The exact status is
tracked in [PROGRESS.md](../PROGRESS.md).

## Current controls

| Area                      | Implemented control                                                                                                                                                                                                                                                                                                                                                                                                       | Boundary / limitation                                                                                                                                                          |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Local secrets             | `.env` and `.env.*` are ignored by Git; `.env.example` is the committed template. `.env` is excluded from the Docker build context.                                                                                                                                                                                                                                                                                       | Local `.env` is not a production secrets manager. Keep it private and never paste its contents into issues or logs.                                                            |
| Settings                  | Required environment and backing-service settings are validated. `SECRET_KEY`, `AUTH_RATE_LIMIT_PEPPER` and `API_KEY_PEPPER` must differ; production requires non-placeholder values of at least 32 characters and secure session-cookie configuration.                                                                                                                                                                   | Length and placeholder checks do not prove entropy or randomness. Production secrets and HTTPS deployment still require operational review.                                    |
| Network exposure          | Compose publishes PostgreSQL, Redis and the API only on `127.0.0.1`.                                                                                                                                                                                                                                                                                                                                                      | This is a local-development topology, not a production ingress or network policy.                                                                                              |
| Database changes          | Alembic owns schema migrations; the API and workers wait for the migration service to complete. Phase 2 adds `users` and `user_sessions`; P3-CP1 adds `datasets`, immutable `dataset_versions`, durable `ingestion_jobs` and a storage-deletion journal. Account identity and dataset ownership are resolved server-side.                                                                                                 | No email verification, account recovery, MFA, account deletion or user-facing session inventory is implemented.                                                                |
| Password services         | Argon2id hashing/verification, NFC normalization, 15–128 Unicode code-point validation, a local common-password denylist and rehash support are wired into registration, login and password change.                                                                                                                                                                                                                       | The denylist is a small curated baseline, not a complete breached-password corpus.                                                                                             |
| Session services          | The API uses 256-bit random opaque tokens, stores only SHA-256 token digests, rotates anonymous sessions on login, and supports current/all-session revocation. Normal sessions have an 8-hour idle timeout; Remember me uses a 15-day idle timeout; both have a 15-day absolute lifetime.                                                                                                                                | Anonymous sessions expire after 30 minutes idle or 2 hours absolute. Activity writes are coalesced, allowing the configured short write interval as a small expiry tolerance.  |
| Session cookies           | Cookies are HttpOnly, host-only, `SameSite=Lax`, `Path=/`; production uses the `__Host-` prefix and requires `Secure`. Remember me adds persistence attributes; normal sessions are browser-session cookies.                                                                                                                                                                                                              | Local development disables `Secure` for HTTP. Production HTTPS, proxy and cookie behavior must be verified in the deployment environment.                                      |
| CSRF                      | `GET /auth/csrf` creates/reuses an anonymous session and returns a session-bound HMAC-SHA-256 token. All unsafe methods require a constant-time verified `X-CSRF-Token`; the browser keeps the token in memory only.                                                                                                                                                                                                      | Stale CSRF failures require a user resubmission; unsafe requests are not automatically replayed.                                                                               |
| Authentication throttling | Redis enforces atomic rolling windows: login email 5 failures/15 minutes, login IP 20 failures/15 minutes plus a 15-minute cooldown, registration IP 5/hour and registration email 3/hour. Email keys are HMAC-pseudonymized; Redis failure returns 503.                                                                                                                                                                  | Trusted `X-Forwarded-For` values are accepted only from configured proxy CIDRs. Limits and progressive delays require production traffic review.                               |
| Authentication API        | Registration is non-authenticating and returns the same generic success response for new/duplicate normalized email addresses. Login errors are generic; authenticated identity comes from the validated server session, not a client-supplied user ID.                                                                                                                                                                   | The public allowlist is health, CSRF bootstrap, registration and login. Account settings currently cover display name, password change, logout and sign-out-everywhere.        |
| Browser session handling  | The frontend uses same-origin credentialed requests, protected routes and safe internal return paths. It stores neither session credentials nor CSRF tokens in local storage.                                                                                                                                                                                                                                             | Browser end-to-end tests against mocked APIs complement, but do not replace, the real-service browser test in the isolated stack smoke.                                        |
| API errors                | Request IDs are server-generated; error responses use a stable envelope and do not include exception text. Structured logs include the request ID and exception type rather than exception contents.                                                                                                                                                                                                                      | This does not replace a future audit log or a full logging/privacy review.                                                                                                     |
| Task queues               | Celery accepts JSON content only, uses separate ingest/training queues, disables its result backend and uses late acknowledgement. PostgreSQL stores job lifecycle, retry due times and dispatch timestamps. The Beat dispatcher publishes due jobs; workers claim jobs atomically and refresh task-ID-bound heartbeat leases.                                                                                            | Redis/Celery is transport, not the source of truth. A lost lease is reconciled and retried up to a bounded attempt count; worker completion must still own the lease.          |
| Dataset API authorization | Dataset list/detail/rename, upload/version, Parquet preview, deletion-impact and deletion routes require a valid account session. Queries are owner-scoped; cross-user dataset IDs return 404. Impact and deletion responses are `no-store` and do not expose storage keys or filesystem paths.                                                                                                                           | CP5 and CP6 are owner-approved and pushed; local Phase 3 lifecycle evidence is recorded.                                                                                       |
| Upload request boundary   | Multipart requests are capped before Starlette spools them; each request accepts one file and a small bounded name field. Per-file bytes are counted during chunked copying; the file extension is allowlisted; the declared MIME type is treated as untrusted.                                                                                                                                                           | Actual content-signature checks and parsing are performed in CP3, not in the request handler. Extension alone does not prove a file is valid.                                  |
| Private dataset storage   | Server-generated owner/dataset/version keys; path traversal rejected; staging files created under a private root; 1 MiB bounded copy chunks; incremental SHA-256; fsync and atomic publish; cleanup on DB failure. Raw uploads and Parquet snapshots share quota accounting. Confirmed deletion journals both file types; a 24-hour reconciler scans staging/raw/Parquet, skips symlinks and retains fresh staging files. | This is local filesystem storage on the shared volume. Production isolation, encryption-at-rest, malware scanning, retention and backup/restore still need operational review. |
| Upload admission          | Per-owner row lock serializes quota calculation; transaction-scoped PostgreSQL advisory lock serializes the global queued-job count. Configured per-file, per-user quota, minimum-free-space and queued-job limits are used.                                                                                                                                                                                              | The queue limit counts database jobs in `queued` state; worker dispatch/recovery and queue lifecycle are CP3.                                                                  |
| Model serialization       | Ruff bans imports from the pickle-family packages and a test proves the rule fires.                                                                                                                                                                                                                                                                                                                                       | This is an import-level guard, not a complete proof that all unsafe deserialization paths are impossible.                                                                      |
| Container image           | The backend image runs as a dedicated non-root user. The normal stack has explicit memory limits and health checks.                                                                                                                                                                                                                                                                                                       | Container limits and health checks do not make an application safe against every malicious input or container escape.                                                          |
| CI                        | Workflow permissions are read-only; third-party actions are pinned to upstream commit SHAs; dependency installation uses committed lockfiles.                                                                                                                                                                                                                                                                             | A workflow definition is not evidence of a passing hosted run. Review the actual Actions run before treating CI as verified.                                                   |

## Secret handling

The committed `.env.example` contains development placeholders only. Create a private `.env` from
it for local work. Use distinct, randomly generated values for `SECRET_KEY`, `API_KEY_PEPPER`, the
planned `AUTH_RATE_LIMIT_PEPPER` and `POSTGRES_PASSWORD`; the database password in `DATABASE_URL`
must match `POSTGRES_PASSWORD`.
The database password must be URL-safe or correctly URL-encoded in the connection URL.

The intended secret roles are deliberately separate:

- `SECRET_KEY` signs the session-bound CSRF HMAC in Phase 2 and the short-lived dataset deletion
  impact token in Phase 3 CP5. It does not sign session cookies and does not hash API keys.
- `AUTH_RATE_LIMIT_PEPPER` was added in P2-CP1 and will key HMAC pseudonyms for normalized
  email identifiers in Redis rate-limit keys. It must not be reused for CSRF or API-key hashing.
  Rotating it resets the email-keyed rate-limit history; it does not affect sessions or passwords.
- `API_KEY_PEPPER` is reserved for the API-key HMAC-SHA-256 in Phase 7. Rotating it invalidates
  all existing API keys because plaintext keys are not retained.
- PostgreSQL credentials authenticate the database service and are not application signing keys.

For production, inject secrets from the deployment platform's secret store. Do not bake them into
images, source files, frontend assets, container build arguments, command-line examples or logs.
Rotations must follow the consequences recorded in ADR-0001 and ADR-0002. A secret value should
be generated using a cryptographically secure random generator; the settings validator cannot
verify how a value was generated.

## Browser, API and session security

The browser-authentication design is implemented in the Phase 2 API and frontend. The API exposes
registration, login, current-user, logout, sign-out-everywhere, profile and password-change routes.
All routes outside the explicit public allowlist require an active server-side session; unsafe
methods additionally require a session-bound CSRF token. Login rotates the anonymous session,
password change and sign-out-everywhere revoke all account sessions, and logout revokes only the
current session. Account identity is derived from the validated session; clients cannot select an
account by submitting a user ID. Authentication responses use `Cache-Control: no-store`.

The browser keeps the CSRF token in memory and relies on the HttpOnly cookie for session transport.
It does not persist either token in local storage. A stale CSRF response refreshes the token but
does not replay the unsafe request; the user must resubmit. The exact controls, timeouts, public
allowlist and checkpoint evidence are recorded in the
[Phase 2 authentication plan](phase-2-authentication-plan.md) and [PROGRESS.md](../PROGRESS.md).

These controls are implemented and have passed the local unit, browser-mock and isolated
PostgreSQL/Redis integration checks. The development environment is not a production deployment:
production HTTPS, trusted-proxy configuration, cookie behavior behind the ingress, secret
management, monitoring and an independent security review remain necessary.

The accepted deployment design uses a separate API-key mechanism for programmatic inference.
Keys are to be shown once, stored only as an HMAC hash keyed by `API_KEY_PEPPER`, never logged, and
revocable. No deployment or inference API-key implementation exists yet.

## Data, uploads and model artifacts

The CP2 upload path enforces the configured per-file byte limit while copying, caps the total
multipart request before parsing, allows only one file per request, enforces per-user raw-upload
quota and minimum free space, hashes the exact uploaded bytes, uses server-generated storage keys,
and persists immutable version/job metadata. The original file is published atomically from a
private staging directory and removed if the corresponding database transaction fails.

CP2 validates the filename extension, not the file's internal signature. The MIME type supplied by
the client is recorded only as untrusted metadata. CP3 validates raw size and SHA-256 against the
persisted upload metadata, checks XLS/XLSX container signatures, caps XLSX archive entry count,
uncompressed size and compression ratio, rejects macro/encrypted workbooks, and parses the first
worksheet only. CSV is read in strict mode with bounded streaming; both formats enforce configured
row/column limits and cell-size limits. Source columns are first scanned as text so leading-zero
identifiers remain strings before the second pass writes Parquet. Profiles contain bounded examples,
distinct-value tracking and top-value counts rather than unbounded cardinality data.

The original upload digest is checked again after parsing before the generated snapshot is published.
The snapshot is staged privately and atomically renamed into its generated key. The per-user quota
counts both original and derived bytes. Celery delivery is idempotent at the database boundary:
claims are atomic, heartbeats require the current task ID, retry attempts are bounded, and stale
leases are requeued or terminally failed. Safe error codes are persisted; raw exception details and
uploaded content are not placed in user-visible error responses. CP4 exposes only a small preview
from a ready Parquet snapshot: at most 50 rows and 50 columns per request, text cells truncated to
200 characters, owner-scoped lookup and `Cache-Control: no-store`.

The CP5 dataset deletion path calculates the full visible impact and binds a five-minute HMAC-SHA-256
token (using a protocol-specific subkey derived from `SECRET_KEY`) to the authenticated owner,
dataset and canonical impact fingerprint. Delete recomputes the impact under database locks; a
changed/expired impact or queued/running ingestion job returns `409`
with a fresh impact and leaves the dataset and files untouched. A confirmed cascade writes every raw
and Parquet storage key to the FK-less deletion journal in the same transaction as the row cascade.
The ingest worker purges journal entries in bounded batches with idempotent removal and capped
exponential retries. Startup and daily reconciliation remove old unreferenced files after a
24-hour grace period. CP6 adds real-service evidence that a browser can upload and inspect a dataset,
confirm deletion and have the ingest worker complete every raw/Parquet deletion-journal entry. Its
21 PostgreSQL/Redis/worker integration tests and one live Chromium lifecycle test pass. CP5 and CP6
are owner-approved and pushed; hosted CP5 CI run #16 passed all three jobs after the workflow-only
`.env` setup fix. CP6 hosted run #17 was queued at the time of this update.

The accepted artifact format is skops, not pickle/joblib. The planned loader must verify the
artifact hash and library versions, use a fixed code-owned trust allowlist, validate the pipeline
structure against its manifest and refuse unsupported types without falling back to an unsafe
serializer. The skops artifact module and full catalog/preprocessing compatibility gate are
future Phase 5 work.

The present Ruff rule catches direct imports of `pickle`, `cloudpickle`, `joblib`, `dill`,
`marshal` and `shelve`. It does not prove safety for indirect or API-based loading paths such as
`numpy.load(..., allow_pickle=True)`, dynamically imported modules, or every possible wrapper.
The `trusted=True` prohibition in ADR-0004 is documented but is not currently enforced by a
dedicated automated check. These are explicit follow-up controls, not reasons to assume the
current import rule is a complete sandbox.

## Resource and service protection

Current settings validate positive limits and cross-field relationships, including keeping the
training, ingest and inference-cache budgets at or below 80% of their configured container
limits. Compose applies container limits; Redis uses AOF persistence and `noeviction`. The
ingest/training separation prevents the two classes of work from sharing a queue. The current
limits are development defaults and must be measured and reviewed before production use.

The local stack uses named persistent volumes. Do not use `docker compose down -v` against the
normal development project unless you intend to erase its database, Redis state and storage. The
stack-smoke script generates a unique project and isolated volumes, and asks for the exact project
name before deleting those disposable resources.

## Production-readiness work still required

Before exposing the service to untrusted users, complete and review at least the following:

- Verify the implemented authentication, authorization, CSRF, session expiry/revocation and rate
  limits behind the production ingress, including real HTTPS cookies and trusted-proxy behavior.
- Decide whether MFA, email verification, account recovery, account deletion and a user-facing
  session inventory are required before public launch; none is implemented in Phase 2.
- Deploy behind HTTPS and a correctly configured reverse proxy; set secure cookies, explicit
  origins, trusted proxy behavior and restrictive response headers.
- Review CP3 content-signature validation, defensive CSV/Excel parsing, row/column enforcement,
  worker idempotency/retries and queue reconciliation against additional adversarial file samples;
  consider a malware scanning service before public uploads.
- The local implementation does not provide a production retention policy or an operational audit
  log; define both before public launch.
- Review production storage isolation, encryption-at-rest, malware scanning, retention, backups and
  restore procedures before handling untrusted production uploads.
- Complete the skops trust/compatibility gate and verify artifacts before loading them.
- Implement API-key storage, show-once delivery, revocation, rate limits and inference resource
  guardrails before enabling deployments.
- Configure production secret storage/rotation, database access restrictions, TLS where
  required, backups and restore drills, monitoring/alerting, dependency and image scanning, and
  an incident-response process.
- Review logs and telemetry for accidental secrets, credentials, personal data or uploaded
  content; define retention and access controls.
- Verify container resource totals against the actual host/VM capacity. Do not assume the local
  development limits are appropriate for a production host.

Passing CP5 CI and CP6 integration evidence validate the development foundation only. They do not
establish that the not-yet-implemented product workflows are safe or production-ready.
