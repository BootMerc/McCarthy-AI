# Phase 4 — Exploration and experiment preparation

**Status:** **Complete.** The owner approved the P4-CP6 implementation and verification evidence
on 2026-12-24. P4-CP1 through P4-CP6 are committed and pushed to `main`; CP6 ends at `c3a9c9e`.
All Phase 4 exit criteria are accepted. Hosted GitHub Actions were not run for CP6 and are not
claimed as passed.

**Governing decisions:** [ADR-0005](adr/0005-preprocessing-contract-and-matrix-format.md),
[ADR-0007](adr/0007-scope-readings.md), [ADR-0009](adr/0009-resource-limits-and-global-protection.md),
and [ADR-0011](adr/0011-development-and-verification-protocol.md).

## 1. Goal and boundary

Phase 4 turns an ingested dataset into a reviewed, reproducible experiment configuration. A user can
explore the dataset, choose a target and features, configure supported cleaning and split options,
inspect leakage and compatibility warnings, and preview the transformed training data with a memory
estimate.

Phase 4 prepares experiments; it does not run model training, save model artifacts, register models,
or expose inference deployments. Those capabilities belong to later phases. The machine-learning
package remains independent of FastAPI, SQLAlchemy, Celery, and Redis.

## 2. Checkpoint sequence

| Checkpoint | Scope                                            | Exit gate                                                                                                                                                    | Status                                           |
| ---------- | ------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------ |
| P4-CP1     | Dataset exploration and profiling visualizations | Profile metrics, type composition, missingness, bounded categorical summaries, numeric ranges, empty states, and existing dataset lifecycle flows are tested | Committed and pushed (`8d18c5f`)                 |
| P4-CP2     | Experiment wizard foundation                     | Authenticated wizard selects an owned ready dataset version, defines the task and target, and preserves the draft while navigating steps                     | Committed and pushed (`acde7b2`)                 |
| P4-CP3     | Column selection and data cleaning               | Feature inclusion/exclusion, dataset-level cleaning, target handling, imputers, encoders, and ordinal order validation are covered                           | Committed and pushed (`89aba48`)                 |
| P4-CP4     | Splits, compatibility, and leakage               | Train/test and optional validation configuration, stratification preconditions, algorithm-option compatibility, and train-only leakage warnings are covered  | Committed and pushed (`96079bb`)                 |
| P4-CP5     | Preprocessing preview and memory estimation      | Training-only fit, held-out transformation, unseen-category behavior, dense/sparse selection, feature/cardinality limits, and memory rejection are tested    | Committed and pushed (`ef555a0`)                 |
| P4-CP6     | Integration and Phase 4 exit                     | End-to-end browser and real-service tests cover the complete experiment-preparation workflow and negative cases                                              | Owner-approved; committed and pushed (`c3a9c9e`) |

Checkpoints are implemented in order. Approval of the phase plan does not authorize later checkpoint
implementation; each checkpoint stops for owner review before it is committed or pushed.

## 3. Accepted product and data contracts

### Experiment entry point

- **Create New Project** starts the guided experiment wizard.
- There is no separate `Projects` table or grouping layer in this MVP ([ADR-0007](adr/0007-scope-readings.md)).
- The wizard must use a dataset version owned by the authenticated user and in the `ready` state.
- Experiment preparation is not model training. The wizard must not queue a training job in Phase 4.

### Data preparation order

The tested preprocessing contract follows this order ([ADR-0005](adr/0005-preprocessing-contract-and-matrix-format.md)):

1. Apply dataset-level operations: duplicate removal, configured drop-rows, and removal/reporting of
   rows whose target is missing.
2. Create the train/test split; optionally create a separate validation split.
3. Fit the preprocessing transformer on training data only.
4. Transform training, validation, and test data with that same fitted transformer.
5. Show the prepared-data preview and its memory estimate. Estimator fitting is Phase 5.

Duplicate removal and drop-rows are dataset-level operations and are not replayed at inference. If
drop-rows is selected, inference rejects missing required values with `422` rather than imputing.
Rows with a missing target are always removed and reported. Ordinal encoding requires a
user-supplied category order.

### Splits, leakage, and compatibility

- Classification is stratified only when every target class has at least two members; otherwise the
  wizard must explain why stratification is unavailable rather than silently changing the split.
- Validation is optional and reported separately from training/test performance. It is used only for
  early stopping where a later training algorithm supports it ([ADR-0007](adr/0007-scope-readings.md)).
- Datetime, free-text, and ID-like columns are excluded by default with a visible warning.
- ID-like, near-perfect single-predictor, and target-identical leakage warnings are calculated from
  the training split only.
- Algorithm-option compatibility is data in a catalog, not scattered per-algorithm conditionals.
  Incompatible settings must be rejected before a run can be queued.

### Matrix format and memory limits

`matrix_format` is `auto` by default and also accepts `dense` or `sparse`:

- Dense is valid when its estimate fits the configured budget.
- Sparse is valid only when every selected option accepts sparse input and at least one selected
  preprocessing step produces sparse output. Otherwise the request names the incompatible option
  and available alternatives.
- Auto selects dense when it fits; otherwise it selects sparse when compatible and within budget.
  If neither fits, the response shows both estimates and the configured budget.
- Categorical cardinality and generated-feature limits come from effective settings, not frontend
  constants. The current defaults are 100 categories per feature and 5,000 generated features.
- Memory estimates use training-split cardinalities and the accepted safety factor. They are
  conservative admission checks, not a claim that runtime memory use is exactly predictable.
- Errors are stable `422` responses with remedies, including `too_many_categories`,
  `too_many_features`, and `memory_estimate_exceeded` ([ADR-0009](adr/0009-resource-limits-and-global-protection.md)).

## 4. P4-CP1 — Dataset exploration

### Scope delivered locally

- Added a dedicated explorer section to the ready dataset-version detail view.
- Added summary metrics for row count, column count, missing cells and numeric columns.
- Added a column-type composition visualization for numeric, categorical, date/time, and other
  inferred fields.
- Added missing-value rates and counts for the six most affected columns. Bar lengths represent the
  actual percentage of rows, not a per-dataset relative scale.
- Added a selectable frequent-value chart for text columns. The UI explicitly states that these
  frequencies come from the bounded values recorded at ingestion and are not a complete distribution
  for high-cardinality columns.
- Added numeric minimum/maximum summaries. The interface explicitly identifies these as observed
  ranges, not histograms; the current ingestion contract does not store numeric histograms.
- Preserved the bounded row preview, version selector, column-detail table, upload/version flows,
  and confirmed-deletion flow.
- Used existing profile metadata only: no API endpoint, database migration, dependency, or new
  ingestion pass was added.

### Verification evidence

| Check                                             | Result                                                                     |
| ------------------------------------------------- | -------------------------------------------------------------------------- |
| Dataset exploration summary and empty-state tests | 5 passed                                                                   |
| Dataset detail and library tests                  | 8 passed                                                                   |
| Full frontend unit suite                          | 23 passed                                                                  |
| TypeScript                                        | Passed                                                                     |
| ESLint                                            | Passed                                                                     |
| Prettier                                          | Passed                                                                     |
| Generated OpenAPI type consistency                | Passed; no API schema change                                               |
| Production Vite build                             | Passed                                                                     |
| Playwright                                        | 9 passed, 1 live-service test skipped by design outside the isolated stack |
| `git diff --check`                                | Passed                                                                     |

P4-CP1 was owner-approved, committed and pushed as `8d18c5f` (`feat(datasets): add dataset
exploration views`). Hosted CI status is not asserted here.

## 5. P4-CP2 — Experiment wizard foundation

### Scope delivered locally

- Replaced the Experiments placeholder with a landing page and a **Create New Project** entry point.
- Added the same entry point to the workspace dashboard. Both open the guided experiment wizard;
  no Projects table or grouping entity was introduced.
- Added the authenticated `/experiments/new` route within the existing `RequireAuth` workspace
  route tree.
- The wizard lists only the signed-in owner's datasets through the existing `GET /datasets`
  endpoint, supports server pagination, and fetches the selected dataset through the existing
  owner-checked `GET /datasets/{dataset_id}` endpoint.
- Only versions with status `ready` are selectable. Queued, processing, and failed versions are
  excluded. A ready version must also have a usable stored column profile before the wizard can
  advance.
- Added classification and regression task selection. Classification can target any profiled
  column; regression targets are restricted to numeric profile types. Changing to a task that
  cannot use the previously selected target clears that target.
- Added a review step showing the selected dataset, immutable version, task, and target.
- Kept the wizard draft in component state so all choices survive forward/back navigation between
  the three steps. Changing the dataset or version resets dependent task/target selections.
- No write endpoint, database migration, Projects entity, experiment persistence, or training queue
  was added. The review step explicitly states that it is not a save or training action.

### Verification evidence

| Check                              | Result                                                   |
| ---------------------------------- | -------------------------------------------------------- |
| Experiment wizard tests            | 5 passed                                                 |
| Dashboard tests                    | 2 passed                                                 |
| Full frontend unit suite           | 28 passed across 5 files                                 |
| TypeScript                         | Passed                                                   |
| ESLint                             | Passed                                                   |
| Prettier                           | Passed                                                   |
| Generated OpenAPI type consistency | Passed; no API schema change                             |
| Production Vite build              | Passed; Vite emitted a non-blocking large-chunk advisory |

P4-CP2 was owner-approved, committed and pushed as `acde7b2` (`feat(experiments): add experiment
setup wizard`). Hosted CI status is not asserted here.

## 6. P4-CP3 — Column selection and data cleaning

### Scope delivered locally

- Added a fourth wizard step for feature selection and cleaning configuration, with state preserved
  while navigating between the dataset, task/target, cleaning and review steps.
- The target is excluded from the feature list and cannot be selected as an input feature. At least
  one non-target feature is required before review.
- Date/time, identifier-like names and likely free-text/high-cardinality string columns are
  excluded by default and show the reason. These are conservative profile-based defaults, not a
  claim that every flagged column is invalid; the owner can explicitly include a flagged column.
- Numeric features support mean, median, constant imputation and dropping rows missing that feature.
  Categorical features support most-frequent or constant imputation and the same drop-rows choice.
  Numeric constant values are validated as finite numbers.
- Categorical features support one-hot and ordinal encoding. Ordinal encoding requires an explicit
  user-provided order, one category per line. The UI validates non-empty, unique and, when the
  ingestion profile has an exact distinct count, complete category lists. It does not infer an
  ordinal order from examples or bounded top values.
- Exact duplicate-row removal is configurable. The target's missing rows are always removed and
  reported during preparation, independent of feature imputation choices.
- The review step summarizes included features and their missing-value and encoding choices.
- No API, database, persistence, training or inference behavior was added. The configuration is
  still a client-side wizard draft. Imputation remains explicitly defined to fit on training rows
  only in the later preparation stage; duplicate removal and drop-rows remain dataset-level steps
  before splitting.

### Verification evidence

| Check                              | Result                                                                 |
| ---------------------------------- | ---------------------------------------------------------------------- |
| Feature configuration helper tests | 5 passed                                                               |
| Experiment wizard tests            | 6 passed                                                               |
| Full frontend unit suite           | 34 passed across 6 files                                               |
| Python unit suite                  | 336 passed, 21 deselected                                              |
| Ruff formatting and lint           | Passed                                                                 |
| mypy                               | Passed; no issues in 31 source files                                   |
| Frontend TypeScript and ESLint     | Passed                                                                 |
| Prettier                           | Passed                                                                 |
| Generated OpenAPI type consistency | Passed; no API schema change                                           |
| Production Vite build              | Passed; non-blocking large-chunk advisory                              |
| Playwright                         | 9 passed, 1 live-service test skipped by design outside isolated stack |
| Docker Compose config              | Passed; no containers started                                          |
| `git diff --check`                 | Passed                                                                 |

All local verification commands exited successfully. P4-CP3 was committed and pushed as
`89aba48`; hosted CI status is not asserted.

## 7. P4-CP4 — Splits, compatibility, and leakage

### Scope delivered locally

- Added a fifth wizard step with train/test percentages, optional validation percentage, and a
  non-negative integer random seed. Defaults are 70% train, no validation split and 30% test.
- Enabling validation starts with a 60/10/30 allocation. All percentages must be non-negative,
  train and test must be non-empty, and the total must equal 100% before review is enabled.
- Classification can request stratification. If complete target-class counts are available, every
  class must have at least two rows. A known singleton class disables no control silently: the
  user must explicitly turn stratification off. If bounded profile counts are incomplete, the UI
  labels eligibility as unknown and leaves the definitive check to preparation. Missing target
  rows are accounted for when checking whether profile counts are complete.
- Regression does not allow stratification. The selected seed and split allocation are included in
  the review summary. Validation remains a separate optional split and is reserved for early
  stopping only where a later algorithm supports it.
- Added data-driven sparse compatibility metadata for the algorithms/options explicitly documented
  in ADR-0005, plus pure validation for KNN tree/metric restrictions, Linear Regression
  `positive=true`, and Ridge solver restrictions. The complete 14-algorithm catalog and executable
  gate remain Phase 5 scope; this checkpoint does not claim to implement them.
- Added a leakage-audit section. Selected identifier-like feature names are called out for review.
  Near-perfect single-predictor and target-identical checks are explicitly deferred because the
  ingestion profile has aggregate summaries rather than row-level relationships. The preparation
  audit must calculate all leakage findings from training rows only; the setup UI does not invent
  leakage findings.
- No API, database, persistence, training or inference behavior changed. Split and compatibility
  configuration remains in the client-side wizard draft. No estimator or training job is run.

### Verification evidence

| Check                                | Result                                    |
| ------------------------------------ | ----------------------------------------- |
| Split and compatibility helper tests | 9 passed                                  |
| Experiment wizard tests              | 7 passed                                  |
| Full frontend unit suite             | 44 passed across 7 files                  |
| TypeScript                           | Passed                                    |
| ESLint                               | Passed                                    |
| Prettier                             | Passed                                    |
| Generated OpenAPI type consistency   | Passed; no API schema change              |
| Production Vite build                | Passed; non-blocking large-chunk advisory |
| `git diff --check`                   | Passed                                    |

All listed local verification commands exited successfully. Python tests, Playwright, Docker
Compose and hosted CI were not run for this frontend-only checkpoint. P4-CP4 was committed and
pushed as `0f97a3d`, `27e9936`, `1363939` and `96079bb`.

## 8. P4-CP5 — Preprocessing preview and memory estimation

### Scope delivered locally

- Added `mccarthy_ml.experiment_preview`, a framework-independent preparation path. It validates
  the draft, applies selected-column duplicate removal, removes missing-target rows, applies
  configured drop-rows operations, creates deterministic train/validation/test partitions, and
  builds a transformed feature matrix without fitting a model estimator.
- Fits imputers and encoders on training rows only. The same fitted transformer is applied to
  validation and test rows. One-hot encoders ignore categories first seen in held-out data and
  report those counts; ordinal encoding uses only the explicit user order and rejects incomplete
  orders, including the all-missing-training fallback case.
- Adds train-only leakage checks for identifier-like columns, target-identical columns, near-
  perfect categorical/numeric classification predictors, and near-perfect numeric regression
  predictors. These are warnings for review, not automatic feature removal.
- Fits each feature pipeline independently so learning imputation statistics and encoder
  categories does not materialize a full transformed training matrix. The training sample is
  bounded; validation and test transformations are exercised in 256-row batches and discarded.
- Validates the random seed against scikit-learn's supported range, accounting for the second
  deterministic seed used when a validation partition is enabled.
- Enforces effective category and generated-feature limits before transformed matrices are
  materialized. Dense and CSR estimates follow ADR-0009 using training rows, selected feature
  widths, and the configured memory safety factor. `auto` prefers dense when it fits, otherwise
  sparse when a one-hot representation is available and the sparse estimate fits. Requests that
  exceed the training budget return stable `422` errors with remedies.
- Adds an owner-scoped `POST /datasets/{dataset_id}/versions/{version_id}/experiment-preview`
  endpoint. It accepts only a ready version owned by the authenticated user, reads only selected
  source columns from the immutable Parquet snapshot, rejects an oversized projected source
  frame using Parquet metadata and the API container's 80% memory headroom, and sends
  `Cache-Control: no-store`.
- Adds the sixth wizard step with matrix-format selection, cleaning and split counts, transformed
  width, memory estimates, unseen-category and leakage warnings, and a bounded training preview.
  The result remains ephemeral: no experiment is saved, no estimator is fitted, and no training
  job is queued.
- Declares SciPy as a direct ML-engine dependency because the CSR output path imports it directly.
  Generated OpenAPI types include the new request and response contracts.

### Verification evidence

| Check                         | Result                                                  |
| ----------------------------- | ------------------------------------------------------- |
| Full Python suite             | 360 passed, 21 deselected                               |
| Ruff                          | All checks passed                                       |
| Mypy                          | No issues found in 32 source files                      |
| Frontend typecheck and ESLint | Passed                                                  |
| OpenAPI type consistency      | Generated types match FastAPI schema                    |
| Prettier                      | All frontend files passed                               |
| Frontend tests                | 46 passed across 7 files                                |
| Production frontend build     | Passed; Vite emitted a non-blocking chunk-size advisory |

P4-CP5 was owner-approved and pushed in four commits ending at `ef555a0`. Playwright, Docker Compose
runtime checks and hosted CI were not run for CP5; those integration checks are part of CP6.

## 9. P4-CP6 — Integration and Phase 4 exit

### Scope delivered

- Added a live Chromium workflow that uses a real ingested Parquet snapshot and takes an authenticated
  owner through dataset selection, task/target, features/cleaning, splits/checks, review, and the
  preprocessing preview endpoint.
- Added PostgreSQL/Redis-backed API integration coverage for successful preparation, cleaning counts,
  owner isolation, unauthenticated access, non-ready versions, invalid target/task combinations,
  no-store response headers, and the absence of persisted experiment state.
- Ran the full unit/quality checks and isolated stack smoke test. It built and started only its
  uniquely named disposable Compose project. The normal development stack was not started or
  modified; the disposable containers, network, volumes and runtime image were removed afterward.
- Reconciled this plan and `PROGRESS.md` with observed local verification output. Hosted CI is not
  claimed because no run for the CP6 candidate was observed.

### Verification evidence

| Check                                                | Result                                                                     |
| ---------------------------------------------------- | -------------------------------------------------------------------------- |
| Live experiment-preparation browser flow             | Passed; 1 Chromium test, 17.4 seconds                                      |
| Real PostgreSQL/Redis experiment-preview integration | Passed; 22 tests                                                           |
| Full Python unit suite                               | Passed; 360 passed, 22 deselected                                          |
| Ruff and mypy                                        | Passed; mypy 32 source files                                               |
| Frontend checks and unit suite                       | Passed; TypeScript, ESLint, Prettier, OpenAPI consistency, 46 Vitest tests |
| Production frontend build                            | Passed; non-blocking Vite chunk-size advisory                              |
| Ordinary Playwright suite                            | Passed; 9 tests                                                            |
| Docker Compose configuration and isolated cleanup    | Passed; migration, readiness and exact-name resource cleanup               |
| `git diff --check`                                   | Passed                                                                     |
| Hosted GitHub Actions                                | Not run                                                                    |

CP6 was implemented and locally verified, then owner-approved on 2026-12-24. The implementation
was committed and pushed in three commits: `018549b` (real-service API integration tests),
`d7089b3` (documentation), and `c3a9c9e` (live browser workflow). The isolated smoke run used
project `mccarthy-stack-smoke-20261223-071949-9bd4dbf2`. The 22 real PostgreSQL/Redis integration
tests, one live Chromium experiment-preparation workflow, 360 Python unit tests, 46 frontend unit
tests, nine ordinary Playwright tests, static checks and the production build passed locally.
Hosted GitHub Actions were not run for CP6. The existing non-blocking Vite bundle-size advisory
remains.

## 10. Phase 4 exit criteria

Phase 4 is complete only when:

- The experiment wizard only admits owned, ready dataset versions and validates task/target choices.
- Column selection and cleaning actions have deterministic, tested semantics.
- Missing target rows are removed and counted; split stratification preconditions are explicit.
- Leakage checks use training data only.
- Preprocessing is fit on training data only and applied unchanged to validation/test data.
- Unseen categories, missing values, ordinal orders, categorical cardinality, generated-feature
  counts, dense/sparse selection, and all incompatible algorithm options have positive and negative
  tests.
- Memory estimates and resource-limit failures happen before expensive materialization or queueing.
- The browser flow and real-service checks pass, documentation matches the implementation, and the
  owner reviews the evidence. **Accepted:** owner review completed on 2026-12-24.

## 11. Change control

This plan is constrained by the accepted ADRs. Changing preprocessing order, matrix compatibility,
memory formulas, split semantics, or wizard scope requires an explicit decision and an updated ADR
before implementation. Training execution and artifact serialization remain outside Phase 4.
