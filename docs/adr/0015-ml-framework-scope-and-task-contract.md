# ADR-0015: ML-framework scope and task contract for the beta

- Status: Accepted on 2027-01-02
- Implemented in: Phase 8 P8-CP5 (decision only; no framework integration approved yet)
- Supersedes: none
- Related: [ADR-0010](0010-pytorch-and-hugging-face-deferred.md)

## Context

ADR-0010 deferred PyTorch and Hugging Face until their task definitions, input data, model
constraints and CPU/GPU requirements could be specified. The current product is a self-hosted,
tabular machine-learning workspace. It ingests CSV, XLSX and XLS into Parquet, supports classification
and regression, and exposes fourteen scikit-learn estimators with optional XGBoost. Immutable model
versions and deployment inference currently rely on the verified skops artifact contract.

The two candidates have different costs. A tabular PyTorch MLP retains the current data modality and
task types but overlaps with existing estimators and introduces a new tensor artifact/runtime path.
Hugging Face text classification adds a new modality and user workflow, but also requires tokenizer
and text contracts, model provenance and license review, pretrained-weight acquisition, larger
artifacts and a new prediction input contract. CPU is the baseline; GPU is optional, and the
development GPU previously recorded for this project has 4 GB of VRAM.

## Decision

**Do not include either PyTorch or Hugging Face in the `v0.9.0-beta` scope.** Retain the current
scikit-learn plus optional XGBoost tabular implementation. Reconsider either candidate after beta
feedback identifies a concrete workload and a reproducible benchmark demonstrates sufficient value
to justify the added dependency, artifact and operational complexity.

The owner approved this decision on 2027-01-02. Reconsider either candidate after beta feedback
identifies a concrete workload and a reproducible benchmark demonstrates sufficient value to
justify the added dependency, artifact and operational complexity.

## Candidate contracts retained for future evaluation

### Tabular PyTorch MLP

- Candidate tasks: binary/multiclass classification and regression.
- Candidate inputs: one target column and selected numeric/categorical columns from the existing
  CSV/XLSX/XLS-to-Parquet dataset workflow.
- Initial matrix target: bounded dense input with train-only preprocessing; no implicit conversion
  of arbitrarily large sparse matrices.
- CPU must remain usable. CUDA is opt-in and subject to measured limits on supported host hardware.
- A dedicated safe tensor artifact format and manifest contract are required; arbitrary PyTorch
  pickle checkpoints must not be loaded by the application.

### Hugging Face text classification

- Candidate task: single-label binary/multiclass text classification only.
- Candidate inputs: one text column and one categorical label column from CSV/XLSX/XLS datasets.
- The design must specify missing/empty text behavior, normalization, tokenization, immutable model
  and tokenizer revisions, truncation, maximum sequence length, class mapping and split/evaluation
  behavior.
- Every selected pretrained model requires an explicit license/terms review and pinned revision.
- CPU remains the baseline; optional GPU use requires measured model-size, sequence-length,
  batch-size and memory limits. Prediction must not download mutable model files at runtime.
- Model weights, tokenizer and configuration assets require a bounded and verifiable artifact
  contract compatible with immutable registry versions and offline prediction.

## Consequences

- No PyTorch or Transformers dependency is added to the default environment or container image.
- No new estimator, text task, adapter, schema or artifact format is introduced for the beta.
- The existing scikit-learn/XGBoost task and deployment contracts remain unchanged.
- Framework expansion becomes evidence-led follow-up work rather than a beta release prerequisite.

## Required verification and change control

The framework decision is accepted for the beta. If a future change selects a framework, its
task/input contract, dependency strategy, model source and licensing policy, safe artifact format,
resource ceilings and acceptance benchmark must be recorded in a superseding ADR before
implementation begins.

No framework package, adapter or artifact loader is authorized by this proposed ADR.
