# ADR-0005: Preprocessing contract and dense/sparse matrix policy

- Status: Accepted, with the owner's change to the matrix policy recorded below
- Implemented in: Phase 4 (configuration, estimates, summary), Phase 5 (training)

## Context

Preprocessing must never leak information from the test data into training, must behave the
same at training and at inference, and must stay within memory limits. The owner rejected a
dense-only design and requires both dense and sparse matrices wherever the selected algorithms
support them, with explicit handling of algorithm compatibility.

## Decision

**Order of operations**, in one tested function:
1. dataset-level steps (column selection, duplicate removal, drop-rows, rows with a missing target)
2. split, stratified for classification when every class has at least two members
3. fit the column transformer on the training split only
4. fit the estimator
5. evaluate on the train, validation and test splits
6. save the preprocessing and the estimator as one artifact

**Contract**
- Duplicate removal and "drop rows" run at dataset level before the split and are not replayed
  at inference.
- Rows with a missing target are always dropped and reported.
- If "drop rows" was chosen, inference rejects missing required values with `422` instead of
  imputing.
- Ordinal encoding needs a user-supplied category order.
- Datetime, free-text and ID-like columns are excluded by default with a warning.
- Leakage warnings (ID-like columns, near-perfect single predictors, a feature identical to the
  target) are computed on the training split only.

**Matrix format.** `matrix_format` is `auto` (default), `dense` or `sparse`.
- `dense` is always valid, subject to the memory check.
- `sparse` is valid only if every selected option accepts sparse input and at least one
  sparse-producing step (one-hot) exists. Otherwise the request returns `422` naming the
  option and the alternatives.
- `auto` picks dense if its memory estimate fits the budget. Otherwise it picks sparse if the
  options accept it and its estimate fits. Otherwise it returns an error showing both estimates.
- Compatibility rules are data in the algorithm catalog, not per-algorithm code. A request that
  scikit-learn would silently change is rejected up front.

| Algorithm | Sparse input | Rule |
|---|---|---|
| Decision Tree, Random Forest, Gradient Boosting, SVC, Lasso, Logistic Regression, XGBoost | accepted for every option tested | none |
| KNN | `chebyshev` raises an error. `kd_tree` and `ball_tree` fall back to brute force with a warning. | with sparse, require `algorithm` in {auto, brute} and reject `chebyshev` |
| Linear Regression | `positive=True` raises an error | reject with sparse |
| Ridge | `svd`, `cholesky` and `saga` raise errors (intercept on sparse) | reject with sparse |

This table is the initial catalog data. The compatibility gate in
[ADR-0004](0004-artifact-format-skops.md) is the source of truth and tests every option in both
formats, plus the dense-versus-sparse comparison.

## Consequences

- The estimator sees a different matrix type only when memory requires it or the user asks.
- Logistic Regression can differ slightly between dense and sparse input, so the gate allows a
  documented tolerance for it alone.

## Design evidence (scratch sandbox, Python 3.12.3, not repository verification)

- Of 122 option-and-dataset combinations, 110 accepted sparse input and 12 raised errors.
- Dense and sparse predictions matched for every algorithm except Logistic Regression, which
  agreed on at least 98.9% of labels. XGBoost probabilities matched on all 569 rows.
- Requesting sparse output with ordinal-only encoding produced a dense matrix.

## Verification

Phase 4 tests cover leakage prevention, unseen categories, the stratification pre-check and the
rejection rules. Phase 5 adds the dense/sparse matrix to the artifact gate.
