# Security

This is a development-stage security baseline, not a production security certification. Phase 2
implements browser authentication and account settings. Dataset handling, model artifacts and
inference controls arrive in their assigned phases. The exact implementation and verification
state is tracked in [PROGRESS.md](../PROGRESS.md).

## Current controls

| Area                      | Implemented control                                                                                                                                                                                                                                                                        | Boundary / limitation                                                                                                                                                         |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Local secrets             | `.env` and `.env.*` are ignored by Git; `.env.example` is the committed template. `.env` is excluded from the Docker build context.                                                                                                                                                        | Local `.env` is not a production secrets manager. Keep it private and never paste its contents into issues or logs.                                                           |
| Settings                  | Required environment and backing-service settings are validated. `SECRET_KEY`, `AUTH_RATE_LIMIT_PEPPER` and `API_KEY_PEPPER` must differ; production requires non-placeholder values of at least 32 characters and secure session-cookie configuration.                                    | Length and placeholder checks do not prove entropy or randomness. Production secrets and HTTPS deployment still require operational review.                                   |
| Network exposure          | Compose publishes PostgreSQL, Redis and the API only on `127.0.0.1`.                                                                                                                                                                                                                       | This is a local-development topology, not a production ingress or network policy.                                                                                             |
| Database changes          | Alembic owns schema migrations; the API and workers wait for the migration service to complete. P2-CP1 adds `users` and `user_sessions`; account identity and session ownership are resolved server-side.                                                                                  | No email verification, account recovery, MFA, account deletion or user-facing session inventory is implemented.                                                               |
| Password services         | Argon2id hashing/verification, NFC normalization, 15–128 Unicode code-point validation, a local common-password denylist and rehash support are wired into registration, login and password change.                                                                                        | The denylist is a small curated baseline, not a complete breached-password corpus.                                                                                            |
| Session services          | The API uses 256-bit random opaque tokens, stores only SHA-256 token digests, rotates anonymous sessions on login, and supports current/all-session revocation. Normal sessions have an 8-hour idle timeout; Remember me uses a 15-day idle timeout; both have a 15-day absolute lifetime. | Anonymous sessions expire after 30 minutes idle or 2 hours absolute. Activity writes are coalesced, allowing the configured short write interval as a small expiry tolerance. |
| Session cookies           | Cookies are HttpOnly, host-only, `SameSite=Lax`, `Path=/`; production uses the `__Host-` prefix and requires `Secure`. Remember me adds persistence attributes; normal sessions are browser-session cookies.                                                                               | Local development disables `Secure` for HTTP. Production HTTPS, proxy and cookie behavior must be verified in the deployment environment.                                     |
| CSRF                      | `GET /auth/csrf` creates/reuses an anonymous session and returns a session-bound HMAC-SHA-256 token. All unsafe methods require a constant-time verified `X-CSRF-Token`; the browser keeps the token in memory only.                                                                       | Stale CSRF failures require a user resubmission; unsafe requests are not automatically replayed.                                                                              |
| Authentication throttling | Redis enforces atomic rolling windows: login email 5 failures/15 minutes, login IP 20 failures/15 minutes plus a 15-minute cooldown, registration IP 5/hour and registration email 3/hour. Email keys are HMAC-pseudonymized; Redis failure returns 503.                                   | Trusted `X-Forwarded-For` values are accepted only from configured proxy CIDRs. Limits and progressive delays require production traffic review.                              |
| Authentication API        | Registration is non-authenticating and returns the same generic success response for new/duplicate normalized email addresses. Login errors are generic; authenticated identity comes from the validated server session, not a client-supplied user ID.                                    | The public allowlist is health, CSRF bootstrap, registration and login. Account settings currently cover display name, password change, logout and sign-out-everywhere.       |
| Browser session handling  | The frontend uses same-origin credentialed requests, protected routes and safe internal return paths. It stores neither session credentials nor CSRF tokens in local storage.                                                                                                              | Browser end-to-end tests against mocked APIs complement, but do not replace, the real-service browser test in the isolated stack smoke.                                       |
| API errors                | Request IDs are server-generated; error responses use a stable envelope and do not include exception text. Structured logs include the request ID and exception type rather than exception contents.                                                                                       | This does not replace a future audit log or a full logging/privacy review.                                                                                                    |
| Task queues               | Celery accepts JSON content only, uses separate ingest/training queues, disables its result backend and uses late acknowledgement.                                                                                                                                                         | The current tasks are smoke tasks; product job state, ownership and retry policy are future work.                                                                             |
| Model serialization       | Ruff bans imports from the pickle-family packages and a test proves the rule fires.                                                                                                                                                                                                        | This is an import-level guard, not a complete proof that all unsafe deserialization paths are impossible.                                                                     |
| Container image           | The backend image runs as a dedicated non-root user. The normal stack has explicit memory limits and health checks.                                                                                                                                                                        | Container limits and health checks do not make an application safe against every malicious input or container escape.                                                         |
| CI                        | Workflow permissions are read-only; third-party actions are pinned to upstream commit SHAs; dependency installation uses committed lockfiles.                                                                                                                                              | A workflow definition is not evidence of a passing hosted run. Review the actual Actions run before treating CI as verified.                                                  |

## Secret handling

The committed `.env.example` contains development placeholders only. Create a private `.env` from
it for local work. Use distinct, randomly generated values for `SECRET_KEY`, `API_KEY_PEPPER`, the
planned `AUTH_RATE_LIMIT_PEPPER` and `POSTGRES_PASSWORD`; the database password in `DATABASE_URL`
must match `POSTGRES_PASSWORD`.
The database password must be URL-safe or correctly URL-encoded in the connection URL.

The intended secret roles are deliberately separate:

- `SECRET_KEY` is reserved for the session-bound CSRF HMAC in Phase 2. It does not sign session
  cookies and does not hash API keys.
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

The future ingestion path must enforce file-size limits while streaming, validate supported file
types, cap rows/columns/categories/features, isolate parsing in the ingest worker, preserve raw
uploads as immutable files and apply per-user storage quotas. Those settings exist, but the upload
path and its runtime enforcement are not yet implemented.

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
CP5 smoke script generates a unique project and isolated volumes, and asks for the exact project
name before deleting those disposable resources.

## Production-readiness work still required

Before exposing the service to untrusted users, complete and review at least the following:

- Verify the implemented authentication, authorization, CSRF, session expiry/revocation and rate
  limits behind the production ingress, including real HTTPS cookies and trusted-proxy behavior.
- Decide whether MFA, email verification, account recovery, account deletion and a user-facing
  session inventory are required before public launch; none is implemented in Phase 2.
- Deploy behind HTTPS and a correctly configured reverse proxy; set secure cookies, explicit
  origins, trusted proxy behavior and restrictive response headers.
- Implement upload validation, streaming limits, quotas, safe file naming, storage isolation,
  retention and confirmed deletion; test malformed and adversarial files.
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

Passing CP5 CI or the Phase 1 stack smoke test validates the development foundation only. It does
not establish that the not-yet-implemented product workflows are safe or production-ready.
