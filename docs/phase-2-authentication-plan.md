# Phase 2 — Authentication design and checkpoint plan

- Status: design plan approved; P2-CP1, P2-CP2 and P2-CP3 implementations are complete, committed and pushed; P2-CP4 implementation and automated verification are complete, awaiting owner review.
- Owner-approved design decisions: 2026-12-17.
- Governing records: [ADR-0001](adr/0001-browser-authentication-server-side-sessions.md),
  [ADR-0007](adr/0007-scope-readings.md), [ADR-0009](adr/0009-resource-limits-and-global-protection.md)
  and [ADR-0011](adr/0011-development-and-verification-protocol.md).
- The README is intentionally unchanged; its status wording will be reconciled separately.

## 1. Goal and boundary

Phase 2 delivers the first real multi-user workflow: account registration, login, logout,
server-side browser sessions, CSRF protection, authentication throttling, and the narrow account
settings surface. It does not add dataset, experiment, model, deployment, or inference workflows.

The browser is a first-party single-page application served from the same origin as the API. The
browser holds only an opaque session cookie and a CSRF token in application memory. The server
owns authentication state and authorization decisions.

This plan is constrained by ADR-0001 and ADR-0007. The details below record the choices approved
for Phase 2; where a prior conversational decision was amended, the amended behavior is the final
one.

## 2. Approved product behavior

### Accounts and registration

- Registration is open; no invitation or administrator approval is required.
- The login identifier is an email address. A separate display name is required.
- Email input is trimmed and lowercased before it is stored, compared, or rate limited. The
  normalized address is unique in PostgreSQL. Dots and `+` aliases are not rewritten.
- Display names are trimmed, 4–50 Unicode code points, may contain letters, numbers, spaces,
  common punctuation and Unicode, and need not be unique.
- Registration accepts email, display name and password. It does not verify email ownership.
- Registration does **not** sign the user in. The browser stays in its anonymous CSRF session and
  moves to the login page.
- New and already-registered email addresses receive the same `200 OK` status and response body. The
  response must not disclose whether an account exists. The neutral message is equivalent to:
  “If this email address was available, account setup is complete. Continue to sign in.”
- A duplicate registration never creates a second account. The database unique constraint is the
  final concurrency guard; an insert race is handled as the same generic response.
- After rate limits and request validation, registration performs the Argon2id password-hash work
  before checking whether the normalized email already exists. This reduces the obvious timing
  difference between new and duplicate addresses without claiming perfect side-channel resistance.

The registration response reduces direct email enumeration; it is not a claim that every possible
timing or behavioral side channel has been eliminated. Registration validation errors and rate
limit responses may still describe malformed input or throttling, but must not reveal account
existence.

### Password policy

- Hash passwords with Argon2id. Start with the OWASP baseline of 19 MiB memory, 2 iterations and
  parallelism 1; benchmark on the development environment before locking the implementation.
- Use a unique random salt per password and store the encoded Argon2id hash with its parameters.
- Do not add a password pepper and do not reuse `SECRET_KEY` or `API_KEY_PEPPER` for password
  hashing.
- Password length is 15–128 Unicode code points after NFC normalization.
- Preserve spaces exactly, preserve case, allow Unicode, and never silently trim or truncate a
  password. Registration and login apply identical NFC normalization and length validation.
- Reject passwords found in a local, versioned common/compromised-password blocklist. Passwords
  are never sent to an external checking service. The blocklist's provenance, license and version
  must be recorded when it is selected; an offline list cannot prove that every breached password
  is covered.
- On successful login, rehash a password when the stored Argon2id parameters are below the current
  policy.
- For a non-existent email, perform a dummy Argon2id verification so the login path does not
  immediately reveal account existence through a trivial timing difference.

### Sessions and cookies

Session tokens are generated from 32 cryptographically random bytes and encoded for the cookie.
PostgreSQL stores only a SHA-256 digest of the token, never the raw cookie value. Each lookup uses
the indexed digest. Session timestamps use UTC and the server/database clock.

| Session                    | Idle timeout | Absolute timeout | Browser cookie                                        |
| -------------------------- | -----------: | ---------------: | ----------------------------------------------------- |
| Normal authenticated login |      8 hours |          15 days | Session cookie; removed when the browser session ends |
| Remember me                |      15 days |          15 days | Persistent cookie, capped at the absolute expiry      |
| Anonymous CSRF session     |   30 minutes |          2 hours | Session cookie                                        |

The 15-day absolute lifetime never slides. Remember me preserves the cookie across browser
restarts; it does not extend the 15-day absolute lifetime. Multiple authenticated sessions across
devices and browsers are allowed without an arbitrary account-wide session cap.

The corresponding configuration defaults are:

| Environment variable                         | Default |
| -------------------------------------------- | ------: |
| `SESSION_IDLE_TIMEOUT_MINUTES`               |     480 |
| `SESSION_REMEMBERED_IDLE_TIMEOUT_MINUTES`    |   21600 |
| `SESSION_ABSOLUTE_TIMEOUT_HOURS`             |     360 |
| `ANONYMOUS_SESSION_IDLE_TIMEOUT_MINUTES`     |      30 |
| `ANONYMOUS_SESSION_ABSOLUTE_TIMEOUT_MINUTES` |     120 |
| `SESSION_ACTIVITY_WRITE_INTERVAL_SECONDS`    |     300 |

Cookie attributes:

| Attribute | Production                | Local development            |
| --------- | ------------------------- | ---------------------------- |
| Name      | `__Host-mccarthy_session` | `mccarthy_session`           |
| HttpOnly  | `true`                    | `true`                       |
| Secure    | `true`                    | `false` over local HTTP only |
| SameSite  | `Lax`                     | `Lax`                        |
| Path      | `/`                       | `/`                          |
| Domain    | omitted (host-only)       | omitted (host-only)          |

The `__Host-` production prefix is used only with HTTPS, `Secure`, `Path=/`, and no `Domain`
attribute. No session token is exposed to JavaScript, local storage, URLs, logs or API responses.

Successful login invalidates the anonymous session and creates a fresh authenticated session with
a new token. A failed login leaves the anonymous session available for a retry. Registration does
not upgrade the anonymous session because registration does not authenticate the user. Logout
revokes only the current session. “Sign out everywhere” and a successful password change revoke
all active sessions, including the current one. Password change requires the current password;
the user must log in again afterward.

Every successful authenticated API request, including background polling, counts as activity.
Persisted activity timestamps are coalesced so a session row is written no more than once every
five minutes. This write throttle
must not make a regularly active session expire; the implementation must test the configured idle
boundary and document any bounded timestamp tolerance. Activity never moves the absolute expiry.
Failed authentication and unauthorized requests do not refresh idle expiry.

### CSRF protection

- A public `GET /auth/csrf` bootstrap endpoint creates or reuses a short-lived anonymous session,
  sets its HttpOnly cookie, returns a session-bound CSRF token and sends `Cache-Control: no-store`.
- The token is HMAC-SHA-256 derived from the session token using `SECRET_KEY`; it is not a JWT and
  is not stored in PostgreSQL.
- The browser holds the token in application memory only and sends it in `X-CSRF-Token` for every
  unsafe method: `POST`, `PUT`, `PATCH` and `DELETE`.
- Registration and login require the anonymous session's CSRF token. Authenticated unsafe requests
  require the authenticated session's token.
- Token comparison is constant-time. Missing or invalid tokens return `403` with stable code
  `csrf_invalid` and no sensitive detail.
- After login/session rotation, the frontend obtains a new token. If a token is stale, the frontend
  obtains a replacement and asks the user to retry; it never automatically replays an unsafe
  request.
- Rotating `SECRET_KEY` invalidates open CSRF tokens but does not revoke stored sessions. The
  frontend must bootstrap a new token after reload.

### Rate limiting and abuse protection

All numeric limits and windows are environment-configurable under ADR-0009. Redis is used for
atomic counters and rolling windows; implementation must use atomic Redis operations (for example,
a Lua script) so concurrent requests cannot exceed a limit through a read/increment race.

| Operation    | Key              |       Limit | Window / response                                           |
| ------------ | ---------------- | ----------: | ----------------------------------------------------------- |
| Failed login | Normalized email |  5 failures | Rolling 15 minutes; temporary throttle until a slot expires |
| Failed login | Client IP        | 20 failures | Rolling 15 minutes; 15-minute cooldown                      |
| Registration | Client IP        |  5 attempts | Rolling 1 hour                                              |
| Registration | Normalized email |  3 attempts | Rolling 1 hour                                              |

Initial configuration names/defaults:

| Environment variable                     | Default |
| ---------------------------------------- | ------: |
| `LOGIN_EMAIL_FAILURE_LIMIT`              |       5 |
| `LOGIN_EMAIL_WINDOW_MINUTES`             |      15 |
| `LOGIN_IP_FAILURE_LIMIT`                 |      20 |
| `LOGIN_IP_WINDOW_MINUTES`                |      15 |
| `LOGIN_IP_COOLDOWN_MINUTES`              |      15 |
| `LOGIN_PROGRESSIVE_BACKOFF_BASE_SECONDS` |       1 |
| `LOGIN_PROGRESSIVE_BACKOFF_MAX_SECONDS`  |      30 |
| `REGISTRATION_IP_ATTEMPT_LIMIT`          |       5 |
| `REGISTRATION_IP_WINDOW_MINUTES`         |      60 |
| `REGISTRATION_EMAIL_ATTEMPT_LIMIT`       |       3 |
| `REGISTRATION_EMAIL_WINDOW_MINUTES`      |      60 |

Login applies progressive response backoff on repeated failures, starting at 1 second and capped
at 30 seconds. Throttling is temporary; accounts are never permanently locked. A successful login
clears that email's failed-login history. It does not clear the shared IP history, which may
include attempts against other accounts. Registration attempts are counted before checking
whether the email already exists, and duplicate registrations count toward the same limits.
No CAPTCHA is included in the MVP.

Redis failure must not silently disable authentication throttling. Registration and login fail
closed with a generic `503` service-unavailable response if the rate limiter cannot be consulted.
Email identifiers in Redis keys must be HMAC-pseudonymized with a dedicated
`AUTH_RATE_LIMIT_PEPPER`; do not put plaintext email addresses in Redis keys. This pepper is
separate from `SECRET_KEY` and `API_KEY_PEPPER`. Client IP resolution must use the direct peer
address unless the request came through an explicitly configured trusted proxy; arbitrary
`X-Forwarded-For` values must not be trusted.

### API authorization and frontend behavior

- Deny by default: every application API endpoint requires an authenticated session unless it is
  explicitly on the public allowlist.
- Public endpoints are limited to health/readiness, CSRF bootstrap, registration and login.
- The user identity comes only from the validated server-side session. The frontend cannot submit
  or override an owner/user ID to select another user's data.
- Missing, expired or revoked sessions return `401`. A CSRF failure returns `403`.
- Login errors use the same generic response for unknown email and incorrect password.
- The frontend has dedicated registration and login routes outside the authenticated application
  shell. The dashboard, datasets, experiments, models, deployments and settings routes are
  protected.
- An unauthenticated navigation redirects to login while preserving only a validated internal
  path. External URLs and protocol-relative paths are rejected as post-login destinations.
- After login, the user returns to the requested internal page. If a session expires during use,
  frontend authentication state is cleared and the user is redirected to login.
- CSRF tokens stay in memory. The session cookie is sent with credentialed same-origin requests;
  no JWT or browser-stored session token is introduced.
- A stale-CSRF `403` refreshes the token and offers an explicit retry. Unsafe requests are never
  automatically replayed.

### Account settings and explicit non-goals

The Phase 2 Settings surface contains only:

1. Display name editing (4–50 characters after trimming; not unique; no current password required).
2. Read-only account email.
3. Password change (current password required; new password follows the full policy; all sessions
   revoked on success).
4. “Sign out everywhere”.

Email verification, password reset/recovery, email changes, social login, MFA, roles/admin
management, teams/sharing, profile pictures, account deletion, device/session management UI and
“remember me” durations beyond the approved 15 days are outside Phase 2. The lack of email
verification means the application cannot prove the registrant owns the submitted address; someone
else could register an address before its owner. The lack of password recovery means a forgotten
password cannot be recovered through the MVP.

## 3. Repository baseline observed before P2-CP1 implementation

At the start of P2-CP1, the repository was at `7506835` on `main`, matching `origin/main`. The
pre-existing untracked `HANDOFF.md` was preserved and remains outside the Phase 2 change set.

Relevant current state:

- `backend/migrations/versions/0001_initial.py` was an empty schema baseline. P2-CP1 adds the
  account and session tables in a new migration without modifying the baseline.
- `backend/mccarthy_api/core/database.py` already exposes the shared SQLAlchemy `Base` and
  request-scoped synchronous PostgreSQL sessions.
- `backend/mccarthy_api/app.py` is a small FastAPI application factory with health endpoints,
  centralized error handling and startup-managed database state. It currently has no product
  routers, auth middleware or authentication dependencies.
- `backend/mccarthy_api/core/settings.py` already had `SECRET_KEY`, session idle timeout, absolute
  timeout and secure-cookie configuration. The pre-CP1 defaults were 480 idle minutes and 168
  absolute hours (7 days); P2-CP1 changes the absolute timeout to 360 hours (15 days) and adds
  remembered/anonymous session settings, activity write interval, rate-limit settings and the
  distinct `AUTH_RATE_LIMIT_PEPPER`.
- `docs/security.md` reserves `SECRET_KEY` for the CSRF HMAC, `AUTH_RATE_LIMIT_PEPPER` for
  pseudonymized Redis rate-limit keys and `API_KEY_PEPPER` for Phase 7 API keys.
- The frontend has a React Router 8 route tree, TanStack Query and a typed OpenAPI client. All
  existing routes currently render under `AppShell`; Phase 2 must add public auth routes and
  protect the existing workspace routes.
- Backend dependencies do not yet include an Argon2 implementation. The dependency and lockfile
  update belong to the relevant Phase 2 checkpoint, not this planning change.

## 4. Proposed implementation checkpoints

Checkpoints are internal to Phase 2 and are completed one at a time under ADR-0011. Each checkpoint
ends with the owner reviewing the changed files and observed verification output before the next
checkpoint starts. P2-CP1 and P2-CP2 have been implemented, owner-approved, committed and pushed.
P2-CP3 is in progress; P2-CP4 and P2-CP5 have not started.

### P2-CP1 — Identity, persistence and configuration

**Implementation status (2026-12-17):** written; local unit, static and isolated real-service
verification passed; owner review pending. The actual changed files and command output are recorded
in `PROGRESS.md`. The isolated smoke-test project remains present pending the owner's cleanup
confirmation; this does not affect the normal Compose project or its volumes.

**Scope**

- Add SQLAlchemy user and session models and a new Alembic migration.
- `users`: UUID primary key, normalized unique email, display name, encoded password hash, and
  UTC creation/update timestamps.
- `user_sessions`: UUID primary key, nullable `user_id` (null means anonymous), unique 32-byte
  token digest, `remember_me`, created/last-seen/idle-expiry/absolute-expiry timestamps and nullable
  `revoked_at`. Add indexes for token digest and active sessions by user. No raw session token,
  password, IP address or user-agent is stored in these tables.
- Add validated environment settings and `.env.example` defaults for the 15-day absolute expiry,
  remembered and anonymous timeouts, activity write interval, all login/registration limits and
  `AUTH_RATE_LIMIT_PEPPER`, plus an explicit `TRUSTED_PROXY_CIDRS` allowlist (empty by default).
  Keep `SECRET_KEY`, `AUTH_RATE_LIMIT_PEPPER` and `API_KEY_PEPPER`
  distinct; production secrets must be non-placeholder, cryptographically random and at least 32
  characters.
- The owner updates the private, ignored `.env` timeout value from 168 to 360 hours during this
  checkpoint; secrets and database credentials are not copied into documentation or Git.
- Preserve ADR-0009's rule that every numeric limit is configurable and the example environment
  file matches code defaults.

**Acceptance and verification**

- Alembic upgrade and downgrade work against a disposable PostgreSQL database; `alembic check`
  reports no model/migration drift.
- Tests prove email uniqueness at the database level, nullable anonymous-session ownership,
  token-digest uniqueness, indexes and timestamp/expiry constraints.
- Settings tests prove all defaults, environment overrides, positive/range constraints, idle not
  exceeding absolute expiry, and distinct secret roles. `.env.example` completeness/synchronization
  tests pass.
- No auth routes or frontend behavior are added in this checkpoint.

### P2-CP2 — Password, session, CSRF and throttling services

**Scope**

- Add Argon2id hashing/verification, NFC password normalization, 15–128 code-point validation,
  local blocklist checks and rehash-on-login behavior.
- Add session creation, lookup, idle/absolute expiry, throttled activity updates, rotation,
  current-session revocation and revoke-all services.
- Add environment-dependent cookie construction/clearing for production and local development.
- Add CSRF HMAC generation/verification using `SECRET_KEY`, with constant-time comparison.
- Add atomic Redis login and registration rate-limit services, `Retry-After` behavior, generic
  unavailable handling and trusted-proxy-aware client IP resolution.

**Acceptance and verification**

- Unit tests cover Argon2id verification, unique salts, NFC-equivalent passwords, case sensitivity,
  preserved spaces, 15/128 boundaries, over-limit rejection without truncation, blocklist rejection
  and rehash upgrades.
- Tests prove that a token digest can authenticate only its matching cookie token, raw tokens are
  never persisted, anonymous sessions cannot authenticate protected requests, and login rotates
  and invalidates the anonymous session.
- Tests cover normal, remembered and anonymous idle/absolute expiries, browser-cookie attributes,
  current-session logout, revoke-all and password-change revocation. Frequent activity must not
  cause premature idle expiry, and absolute expiry must never slide.
- CSRF tests reject missing, malformed and wrong-session tokens; accept a valid token; verify
  `SECRET_KEY` rotation invalidates CSRF while leaving stored sessions valid; and confirm the
  frontend must obtain a fresh token after rotation.
- Redis integration tests cover rolling windows, concurrent increments, per-email/per-IP
  isolation, registration counting for duplicate emails, cooldowns, backoff and fail-closed
  behavior when Redis is unavailable.
- Tests prove untrusted forwarded headers cannot spoof the client IP and plaintext email does not
  appear in Redis keys.

### P2-CP3 — Authentication API and account settings

**Scope**

- Add the CSRF bootstrap, registration, login, current-user, logout and sign-out-everywhere API
  endpoints, plus display-name and password-change endpoints.
- Add a default-deny authenticated-user dependency and apply it to all application routers;
  explicitly allowlist only health/readiness and the required public authentication endpoints.
- Make registration return identical status/body for new and already-registered normalized
  addresses, and keep registration anonymous. Login uses generic invalid-credentials responses.
- Enforce current-password verification and revoke every active session after a successful
  password change.
- Generate/update OpenAPI schemas and typed frontend API bindings.

**Acceptance and verification**

- Integration tests against real PostgreSQL and Redis cover registration, duplicate registration,
  concurrent duplicate registration, login success/failure, remember-me cookies, logout,
  sign-out-everywhere, session expiry/revocation, password change and display-name changes.
- Registration responses for new and existing email addresses have the same `200 OK` status and response
  body; neither response signs in the user. Login responses do not reveal whether the email exists.
- Protected endpoints return `401` without an active session. Public endpoints are limited to the
  allowlist. A user cannot read or change another user's account by supplying another user ID.
- Every unsafe route rejects missing/invalid CSRF with `403 csrf_invalid`.
- OpenAPI generation is deterministic and its drift check passes.

### P2-CP4 — Frontend authentication and account experience

**Scope**

- Add registration and login screens, including Remember me, password visibility and clear
  validation/error states.
- Add an in-memory CSRF token provider and same-origin credentialed API behavior.
- Add a session/current-user query and protected route layout. Move unauthenticated users to the
  login page and preserve only safe internal return paths.
- Replace the generic Settings placeholder with the approved account settings surface.
- Add explicit session-expired and stale-CSRF recovery states. Do not store credentials, session
  tokens or CSRF tokens in local storage.

**Acceptance and verification**

- Component tests cover login/register validation, generic registration outcome, login errors,
  Remember me submission, current-user loading, protected route redirects and settings updates.
- Browser tests cover a new registration followed by manual login, duplicate registration with
  indistinguishable response, normal and remembered cookies, redirect back to an internal route,
  rejection of external return URLs, logout, session expiry and password change/re-login.
- Tests prove CSRF tokens stay in memory and unsafe requests are not automatically replayed after
  a `403`.
- Frontend lint, typecheck, unit tests, production build and Playwright Chromium tests pass.

**Implementation and verification (2026-12-18).** The frontend now includes the in-memory CSRF
provider and same-origin API middleware, registration and login forms, protected route handling,
safe internal return paths, session-expiry signaling, the account settings surface, and current-
session/sign-out-everywhere actions. Password changes revoke the current account's sessions and
return the user to sign-in. Stale CSRF responses refresh the token and ask the user to resubmit;
unsafe requests are not replayed. The browser stores no session or CSRF token in local storage.

The implementation is recorded in `frontend/src/lib/api/client.ts`,
`frontend/src/lib/api/csrf-token.ts`, `frontend/src/features/auth/`,
`frontend/src/app/router.tsx`, and `frontend/src/components/layout/app-shell.tsx`. Component tests
are in `frontend/src/features/auth/auth-pages.test.tsx`; browser flows are in
`frontend/e2e/auth.spec.ts`, and the existing workspace smoke test now supplies a mocked session
in `frontend/e2e/workspace.spec.ts`.

Observed verification: `scripts/verify.ps1 -SkipE2E` passed, including 289 Python tests (12
deselected), 10 frontend tests, formatting, Ruff, mypy, ESLint, TypeScript, OpenAPI type drift,
production build, Compose configuration and `git diff --check`. The separate
`npm run test:e2e -- --workers=1` run passed all 9 Chromium tests. The browser tests mock the API;
they verify browser behavior and cookie handling but do not replace the real PostgreSQL/Redis
authentication integration gate in P2-CP5. The owner directed work to proceed to P2-CP5 on
2026-12-18, approving the CP4 checkpoint. CP4 was committed and pushed as `c745252`.

### P2-CP5 — Security integration and Phase 2 exit gate

**Scope**

- Run the complete authentication flow against the disposable real PostgreSQL/Redis Compose
  stack and the browser.
- Review race conditions, enumeration behavior, rate-limit concurrency, session rotation,
  revocation, expiry, cookie attributes, CSRF and cross-user authorization.
- Update `PROGRESS.md` with exact changed files, commands, observed output and owner review.
- Update `docs/security.md` to distinguish Phase 2 controls that are implemented from any remaining
  limitations. Do not alter the README in this checkpoint unless the owner separately asks.

**Acceptance and verification**

- Full backend unit and integration suites pass against real services.
- Full frontend test/build/lint/typecheck and Playwright suites pass.
- `scripts/verify.ps1` passes, the isolated stack-smoke test passes, and hosted CI passes on the
  exact candidate commit.
- The complete Phase 2 acceptance list in the roadmap is evidenced, and the owner approves the
  checkpoint before Phase 3 planning begins.

**Implementation and verification (2026-12-18).** Added a live Playwright authentication flow
that runs against the API in the disposable PostgreSQL/Redis Compose stack. It exercises
registration, manual sign-in, HttpOnly cookie rotation, profile update, password change,
Remember me and sign-out-everywhere. The live test is skipped during the ordinary mock-based
Playwright suite and is explicitly enabled by `scripts/stack-smoke.ps1`. The Vite proxy accepts a
temporary API target so the browser remains same-origin while the API uses the isolated random
host port. The Playwright configuration does not reuse an unrelated development server for this
live test.

The stack runner now builds the shared backend image once, starts its unique Compose project,
waits for PostgreSQL, Redis, the API and both workers, runs the integration suite, runs the live
Chromium test, and then removes only the uniquely named project after exact-name confirmation.
The owner’s other Compose resources and volumes are not targeted.

Observed verification: `scripts/verify.ps1` passed with 289 Python tests (12 deselected), 10
frontend tests, 9 mock-based Chromium tests passed and the live test intentionally skipped, plus
formatting, lint, type checks, OpenAPI drift, production build and Compose validation. The
separate `scripts/stack-smoke.ps1` run passed: 12 real-service integration tests passed in
12.07 seconds and the live Chromium authentication test passed in 4.1 seconds. The disposable
stack's containers, network and three volumes were removed after the exact project name was
confirmed. `docs/security.md` was updated to distinguish implemented controls from remaining
limitations. The owner approved P2-CP5 on 2026-12-19, completing Phase 2. The checkpoint was
committed and pushed as `778d66839419b05fa4333e99f80a720bc7a1a977`; hosted GitHub Actions run #8
passed all backend-quality, frontend-quality and Compose-integration jobs on that commit. The later
logo polish commit `1b8bde177e3abbadadc24138bd04cf8da8e3f96c` also passed hosted Actions run #9.

## 5. Phase 2 exit checklist

- [x] Open registration with normalized unique email and 4–50 character display name.
- [x] Registration does not disclose email existence and does not authenticate the new user.
- [x] Argon2id password hashing, Unicode policy, local blocklist and generic login failures work.
- [x] Normal and Remember me sessions enforce idle and 15-day absolute expiry.
- [x] Anonymous CSRF sessions expire after 30 minutes idle or 2 hours absolute.
- [x] Login rotates the anonymous session; logout and revoke-all work; password changes revoke all.
- [x] CSRF is required and session-bound on every unsafe method.
- [x] Login and registration rate limits work across concurrent requests and Redis failure.
- [x] Protected API endpoints deny unauthenticated access and enforce per-user ownership.
- [x] Frontend redirects, safe return paths, login, registration and account settings work.
- [x] Real-service integration tests and browser tests pass; documentation and owner approval are
      recorded (owner-approved 2026-12-19). Hosted CI passed on the pushed CP5 commit in run #8.

## 6. Not part of this approval

The original planning approval authorized the checkpoint plan and product/security decisions, not
the automatic implementation or completion of later checkpoints. Implementation remains limited
to the individually approved checkpoint, with changed files and observed verification evidence
reviewed by the owner under ADR-0011 before the next checkpoint begins.
