# ADR-0007: Scope readings: wizard, settings, email, validation split

- Status: Accepted
- Implemented in: Phase 2 (settings, no email flows), Phase 4 (wizard, validation split)

## Context

The original specification leaves four product terms open. Each choice changes the data model,
so they are fixed here.

## Decision

- **"Create New Project"** starts the guided experiment wizard. There is no separate Projects
  table and no grouping layer in every query.
- **Settings** covers display name, password change and "sign out everywhere". Nothing else.
- **Email verification and password reset** are excluded from the MVP, because no mail
  infrastructure is in scope.
- **The validation split** is optional and reported separately from training and test
  performance. It is used only for early stopping where an algorithm supports it.

## Consequences

- A user who forgets their password cannot recover the account in the MVP.
- Adding projects later means adding a grouping entity and a migration. Nothing in the MVP
  blocks that.

## Verification

Phase 2 and Phase 4 tests cover the wizard flow, the settings endpoints and the split reporting.
