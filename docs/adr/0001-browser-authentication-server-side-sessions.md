# ADR-0001: Browser authentication with server-side sessions

- Status: Accepted; amended 2026-12-17 with owner-approved Phase 2 session and CSRF details
- Implemented in: Phase 2
- Implementation status: not implemented. Phase 1 contains preparatory settings
  (`SECRET_KEY`, `SESSION_IDLE_TIMEOUT_MINUTES`, `SESSION_ABSOLUTE_TIMEOUT_HOURS`,
  `SESSION_COOKIE_SECURE` and `CORS_ALLOWED_ORIGINS`) but no session model, auth route, cookie or
  CSRF implementation. The current absolute-timeout default is 168 hours; P2-CP1 changes it to
  the owner-approved 360 hours and adds the remembered/anonymous settings. [PROGRESS.md](../../PROGRESS.md)
  records implementation and verification status.

## Context

The web app is a first-party single-page application served from the same origin as the API
(the Vite dev proxy locally, a reverse proxy in production). Users need a real logout and
server-side revocation, and a token that JavaScript can read widens the damage of any
cross-site scripting bug.

## Decision

- The browser holds an opaque, cryptographically random 256-bit session token in an HttpOnly
  cookie (SameSite=Lax, `Path=/`, host-only, Secure outside local development). Production uses
  `__Host-mccarthy_session`; local HTTP development uses `mccarthy_session`. Normal login and
  anonymous cookies are browser-session cookies. Remember-me cookies persist across browser
  restarts but never beyond the absolute expiry.
- PostgreSQL stores only a SHA-256 digest of the raw cookie token in `user_sessions`; it never
  stores the raw token. The table supports anonymous sessions with a nullable `user_id` as well
  as authenticated sessions.
- A CSRF token bound to the session is required in a request header on every unsafe method
  (POST, PUT, PATCH, DELETE). A public CSRF bootstrap creates/reuses a short-lived anonymous
  session. The token is an HMAC-SHA-256 of the session token keyed with `SECRET_KEY`, so it is
  bound to the session without being stored. It is returned to the browser, kept in memory and
  sent in `X-CSRF-Token`. Missing/invalid tokens return `403`; unsafe requests are not replayed
  automatically after a stale-token response. `SECRET_KEY` is reserved for CSRF: it does not sign
  session cookies or hash API keys (`API_KEY_PEPPER` is reserved for API keys in ADR-0002).
- Logout, "sign out everywhere" and a password change revoke sessions on the server.
- Normal authenticated sessions expire after 8 hours idle; Remember me sessions expire after
  15 days idle. Both have a non-sliding 15-day absolute expiry. Anonymous sessions expire after
  30 minutes idle or 2 hours absolute. Activity timestamps are persisted no more than once every
  5 minutes per session; the implementation must prove this does not prematurely expire active
  sessions. Timeout values are environment-configurable and validated.
- Successful login rotates and invalidates the anonymous session. Multiple authenticated
  sessions across devices are allowed. Logout revokes the current session; sign out everywhere
  and password change revoke all active sessions.
- Login and registration are rate limited in Redis with independent email and IP counters.
  Login defaults are 5 failed attempts per normalized email per 15 minutes and 20 failed attempts
  per IP per 15 minutes, with a temporary 15-minute IP cooldown and progressive response backoff
  capped at 30 seconds. Registration defaults are 5 attempts per IP and 3 per normalized email
  per hour. Limits are configurable under ADR-0009; no permanent account lockout or CAPTCHA is
  used. `AUTH_RATE_LIMIT_PEPPER` separately HMAC-pseudonymizes email identifiers in Redis keys.
- Programs that call a deployed model use API keys, a separate mechanism
  ([ADR-0002](0002-inference-hosting-and-api-keys.md)). Browser sessions are never used for
  server-to-server calls.

## Consequences

- Each authenticated request does an indexed session lookup in Postgres.
- There is no JWT library and no refresh-token flow. Swagger UI works after login on the
  same origin.
- CORS needs explicit origins. The settings validation rejects wildcards, which cannot be
  combined with cookie authentication.
- Rotating `SECRET_KEY` invalidates open CSRF tokens only. Sessions stay valid, and open pages
  must be reloaded to get a new token.
- Redis failure does not disable authentication throttling: registration and login fail closed
  with a generic service-unavailable response when the rate limiter cannot be consulted.

## Alternatives considered

A short-lived JWT access token with a rotating refresh cookie: more moving parts (refresh
races) and no benefit for a first-party single-page application.

## Verification

Phase 2 tests cover login, logout, revocation, expiry, CSRF and cross-user access. For the CSRF
token and the role of `SECRET_KEY`, they must show that:

- an unsafe request without a valid CSRF token is rejected;
- a CSRF token fails when it is used with a different session;
- changing `SECRET_KEY` invalidates open CSRF tokens and leaves sessions valid.

The session, rate-limit, cookie, password and CSRF details and their checkpoint-level acceptance
tests are specified in [the Phase 2 authentication plan](../phase-2-authentication-plan.md).
The settings rules are covered by the Phase 1 and Phase 2 configuration tests.
