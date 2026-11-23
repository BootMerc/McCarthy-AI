# ADR-0010: PyTorch and Hugging Face deferred to a Phase 8 checkpoint

- Status: Accepted
- Implemented in: Phase 8

## Context

The specification names PyTorch and Hugging Face Transformers but does not say which tasks,
data types or models they cover. An adapter interface designed from guesses about them would
shape the scikit-learn engine around the wrong assumptions.

## Decision

- The MVP ships scikit-learn (with optional XGBoost) only.
- The task definitions for PyTorch and Hugging Face are made at a checkpoint before Phase 8.
  The candidates are a tabular MLP (PyTorch) and text-classification fine-tuning from a CSV
  (Hugging Face).
- Both default to CPU. A GPU is an opt-in profile, and the development GPU has 4 GB of video
  memory, so only small models are in scope.
- The framework adapter interface stays minimal and provisional until a second framework
  exists ([ADR-0013](0013-architecture-style.md)).

## Consequences

- No PyTorch or Transformers dependency is installed before Phase 8.
- The adapter may change when the second framework arrives. That is accepted.

## Verification

The Phase 8 checkpoint records its own decisions in a new ADR.
