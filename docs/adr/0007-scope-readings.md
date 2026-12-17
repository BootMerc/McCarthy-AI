# ADR-0007: Scope readings: wizard, settings, email, validation split

- Status: Accepted; amended 2026-12-17 with owner-approved Phase 2 account scope
- Implemented in: Phase 2 (settings, no email flows), Phase 4 (wizard, validation split)

## Context

The original specification leaves four product terms open. Each choice changes the data model,
so they are fixed here.

## Decision

- **"Create New Project"** starts the guided experiment wizard. There is no separate Projects
  table and no grouping layer in every query.
- **Settings** covers display name (4–50 characters after trimming), read-only email, password
  change and "sign out everywhere". Display names are not unique. Nothing else is in the Phase 2
  settings surface.
- Registration is open and uses normalized email plus password. Registration responses do not
  reveal whether an email already exists, and registration does not automatically authenticate
  the user; users log in manually after registration.
- **Email verification, email changes and password reset/recovery** are excluded from the MVP,
  because no mail infrastructure is in scope. The application therefore cannot prove the
  registrant owns the submitted address, and forgotten passwords cannot be recovered in the MVP.
- **The validation split** is optional and reported separately from training and test
  performance. It is used only for early stopping where an algorithm supports it.

## Consequences

- A user who forgets their password cannot recover the account in the MVP.
- Adding projects later means adding a grouping entity and a migration. Nothing in the MVP
  blocks that.

## Verification

Phase 2 tests cover registration privacy, account settings and the authentication flows described
in [the Phase 2 authentication plan](../phase-2-authentication-plan.md). Phase 4 tests cover the
wizard flow and validation-split reporting.
