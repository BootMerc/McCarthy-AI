# ADR-0001: Browser authentication with server-side sessions

- Status: Accepted
- Implemented in: Phase 2
- Implementation status: not implemented. CP1 contains only the settings this decision relies
  on (`SECRET_KEY`, `SESSION_IDLE_TIMEOUT_MINUTES`, `SESSION_ABSOLUTE_TIMEOUT_HOURS`,
  `SESSION_COOKIE_SECURE` and `CORS_ALLOWED_ORIGINS`) and their validation.
  [PROGRESS.md](../../PROGRESS.md) records when this changes.

## Context

The web app is a first-party single-page application served from the same origin as the API
(the Vite dev proxy locally, a reverse proxy in production). Users need a real logout and
server-side revocation, and a token that JavaScript can read widens the damage of any
cross-site scripting bug.

## Decision

- The browser holds an opaque, random session token in an HttpOnly cookie (SameSite=Lax,
  Secure outside local development). Postgres stores only a hash of the token
  (`user_sessions`).
- A CSRF token bound to the session is required in a request header on every unsafe method
  (POST, PUT, PATCH, DELETE). The token is an HMAC of the session identifier keyed with
  `SECRET_KEY`, so it is bound to the session without being stored. `SECRET_KEY` has no other
  role: it does not sign session cookies (they hold opaque tokens) and it does not hash API
  keys ([ADR-0002](0002-inference-hosting-and-api-keys.md) uses `API_KEY_PEPPER`).
- Logout, "sign out everywhere" and a password change revoke sessions on the server.
- Idle and absolute expiry come from the environment (`SESSION_IDLE_TIMEOUT_MINUTES`,
  `SESSION_ABSOLUTE_TIMEOUT_HOURS`). Settings validation rejects an idle timeout longer than
  the absolute lifetime.
- Login attempts are rate limited.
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

## Alternatives considered

A short-lived JWT access token with a rotating refresh cookie: more moving parts (refresh
races) and no benefit for a first-party single-page application.

## Verification

Phase 2 tests cover login, logout, revocation, expiry, CSRF and cross-user access. For the CSRF
token and the role of `SECRET_KEY`, they must show that:
- an unsafe request without a valid CSRF token is rejected;
- a CSRF token fails when it is used with a different session;
- changing `SECRET_KEY` invalidates open CSRF tokens and leaves sessions valid.

The settings rules are covered by the CP1 tests.
