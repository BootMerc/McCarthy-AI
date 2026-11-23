# ADR-0006: Live updates by polling

- Status: Accepted
- Implemented in: Phase 5

## Context

The training monitor must show job status, stage, elapsed time and logs while a job runs.
WebSockets or server-sent events need extra infrastructure and sticky connections. Most of the
information changes at most every few seconds.

## Decision

- The frontend polls with TanStack Query every 1 to 2 seconds while a job is queued or running
  and stops when it reaches a terminal state.
- The monitor shows the real stage and elapsed time. Logs are fetched incrementally with an
  `after` cursor.
- A percentage appears only when an estimator reports real iterations. No MVP estimator does,
  so the monitor shows stages, not a progress bar. Progress is never invented.
- There are no WebSockets and no server-sent events.

## Consequences

- Updates can lag by one polling interval.
- The design has no extra service, no connection state and no reconnection logic. A push
  channel can be added later behind the same endpoints.

## Verification

Phase 5 tests the job and log endpoints, and the frontend tests the polling states.
