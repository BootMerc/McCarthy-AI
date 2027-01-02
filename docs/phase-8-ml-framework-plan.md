# Phase 8 — P8-CP5 ML-framework scope and task-contract decision

**Status:** Complete; owner-approved and direct-pushed to `main` as `b72c0ea` on 2027-01-02. Hosted CI runs #231 and #232 passed.

## Objective

Resolve the deferred PyTorch and Hugging Face question from ADR-0010 before introducing another
machine-learning framework. The checkpoint must define the tasks, input formats, model boundaries,
runtime resources, artifact requirements and dependency policy for any framework admitted to the
`v0.9.0-beta` scope. A decision not to add either framework is a valid outcome.

This is a decision and contract checkpoint, not an implementation commitment. Do not install a
heavyweight dependency, add an adapter, change the model artifact format or alter the Compose runtime
until the owner approves the decision ADR.

## Current product contract

- Dataset uploads accept CSV, XLSX and legacy XLS. Ingestion produces an immutable Parquet snapshot.
- The training workflow is tabular. It supports classification and regression with selected columns,
  train-only preprocessing, deterministic splits and task-specific evaluation.
- The current estimator catalog contains seven classification and seven regression estimators across
  scikit-learn, with XGBoost available as an optional dependency.
- Registered model versions retain verified artifacts and manifests. Deployment activation and
  prediction currently use the established scikit-learn/skops artifact contract.
- Training and inference run locally in the self-hosted Compose application. There is no paid hosted
  inference service in the product contract. CPU is the baseline; a GPU is optional and the previously
  recorded development GPU has 4 GB of VRAM.
- Dataset upload limits are not automatically valid training limits. Any new model type needs its own
  bounded row, feature/token, memory, execution-time and artifact-size contract.

The existing dataset and training contracts are defined in the
[Phase 3 dataset plan](phase-3-dataset-plan.md), [Phase 5 training plan](phase-5-training-plan.md),
[ADR-0004](adr/0004-artifact-format-skops.md), and [ADR-0005](adr/0005-preprocessing-contract-and-matrix-format.md).

## Candidate A — tabular PyTorch MLP

**Task scope if selected**

- Binary and multiclass classification, plus regression.
- One selected target column and the existing selected numeric/categorical tabular feature columns.
- CSV, XLSX and XLS remain upload formats; the model consumes the ingested Parquet snapshot through
  the tabular preparation pipeline. No raw image, audio, free-text sequence or arbitrary tensor input.
- Reuse the existing deterministic split and train-only preprocessing contract. Dense input is the
  initial compatibility target; sparse matrices must not be silently materialized into unbounded dense
  arrays.

**Benefits and costs**

- Adds a neural tabular baseline while retaining the product's current data modality and task types.
- Does not add a new user-facing task type. It overlaps with the existing linear, tree and boosting
  estimators, so comparative evidence is needed to justify its training cost and maintenance burden.
- Requires a separately versioned model configuration and safe tensor-weight artifact path; the
  existing skops loader must not be used to load arbitrary PyTorch checkpoints.
- CPU training must remain usable without CUDA. GPU acceleration would be opt-in and must fit the
  supported host profile; 4 GB VRAM cannot be treated as a universal guarantee.

## Candidate B — Hugging Face text classification

**Task scope if selected**

- Single-label binary or multiclass text classification only for the initial scope.
- One selected text column and one categorical label column from an ingested tabular dataset.
- CSV, XLSX and XLS remain upload formats; the text and label values are read from the Parquet
  snapshot. Regression, multi-label classification, pairwise ranking and generation are out of scope.
- The contract must specify text normalization, missing/empty text handling, tokenizer revision,
  truncation and maximum sequence length, class mapping and evaluation behavior before implementation.

**Benefits and costs**

- Adds a materially new data modality and user-visible classification workflow.
- Requires tokenization, sequence batching, text-specific split and leakage checks, model provenance,
  pretrained-weight acquisition, cache management and a text-capable prediction schema.
- Every selected pretrained model needs a pinned immutable revision and an explicit license/terms
  review. The training and deployment path must not rely on downloading mutable model files at
  prediction time.
- CPU remains the required baseline. GPU support is opt-in, with explicit model-size, sequence-length,
  batch-size and memory limits appropriate to the 4 GB development GPU. The limits must be measured,
  not guessed.
- Model weights and tokenizer/configuration assets need a bounded, verifiable artifact format and
  must be retained with each immutable model version. Arbitrary pickle-based checkpoints are not an
  acceptable trust boundary.

## Comparative assessment and proposed recommendation

The current beta is explicitly a self-hosted tabular machine-learning workspace. Scikit-learn and
optional XGBoost already cover classification and regression with fourteen catalog entries. A tabular
MLP would increase dependency, packaging, artifact and resource complexity without adding a new data
modality or task. Hugging Face text classification would add a new modality, but it also needs
end-to-end product work across data selection, preparation, model provenance, artifact storage,
deployment input validation and CPU/GPU resource policy. Neither candidate has a measured benefit or
accepted workload benchmark in the repository yet.

**Accepted decision: include neither framework in `v0.9.0-beta`.** Keep the current
scikit-learn + optional XGBoost tabular implementation as the beta model scope. Revisit either
candidate after beta feedback identifies a concrete workload and a reproducible benchmark demonstrates
that its expected value justifies the added runtime and maintenance cost. This does not rule out
PyTorch or Hugging Face as a later optional capability.

The owner approved this outcome on 2027-01-02. The other evaluated outcomes remain documented for
future reconsideration, but they are not part of the accepted beta scope:

1. Keep both candidates out of the beta (recommended).
2. Admit the tabular PyTorch MLP only, with the exact task and resource contract above refined by a
   benchmark.
3. Admit Hugging Face text classification only, with pinned model, tokenizer, license and runtime
   limits selected before implementation.
4. Admit both, with separate task contracts and separately bounded artifact/runtime paths.

## Required owner decision

ADR-0015 records the accepted decision. Any future proposal to add a framework must identify:

- which candidate(s), if any, are included in the beta;
- exact task types, target/feature selection and accepted source/input formats;
- CPU baseline and optional GPU profile, including measured resource ceilings;
- dependency installation strategy, including keeping unused frameworks out of the default image;
- model source, revision pinning and license/terms review for any pretrained model;
- artifact serialization, manifest integrity, registry compatibility and offline prediction behavior;
- the acceptance benchmark and negative/security tests required before a capability can ship.

No code or dependency changes are part of this checkpoint until that decision is approved. If the
owner accepts the recommendation to add neither, CP5 can close with the decision recorded and the
framework implementation remains outside the beta scope.

## Exit criteria

- Current product and artifact boundaries are reviewed against both candidates.
- The owner selects one explicit outcome from the decision set above. **Complete:** outcome 1 was
  selected and approved on 2027-01-02.
- ADR-0015 records the accepted decision and the applicable task, input, resource, dependency and
  artifact boundaries. **Complete:** ADR-0015 is accepted; no framework integration is authorized.
- The roadmap and `PROGRESS.md` reflect the accepted decision.
- No framework is installed or integrated merely because it was evaluated.
