# ADR-0004: skops artifacts with a fixed allowlist and a compatibility gate

- Status: Accepted, with the owner's additional requirements recorded below
- Implemented in: Phase 1 (import ban), Phase 5 (artifact module and gate)

## Context

Pickle-based formats, including joblib, execute code when a file is loaded. A model artifact
is stored on disk, downloaded by users and loaded by the API, so loading must not be able to
run attacker-chosen code. The owner requires that compatibility is verified across all 14
algorithms and their complete preprocessing pipelines, that the allowlist covers every
required estimator and transformation type, that unsupported types are reported explicitly,
and that there is no silent fallback to joblib or any other unsafe serializer.

## Decision

Artifacts are saved and loaded with skops only.

**Allowlist.** Types skops does not trust by default are trusted explicitly from a constant
list in code. The list is never derived from the file being loaded.

| Type | Needed by |
|---|---|
| `numpy.dtype` | every pipeline |
| `sklearn.tree._tree.Tree` | Decision Tree, Random Forest, Gradient Boosting |
| `sklearn.neighbors._kd_tree.KDTree`, `sklearn.neighbors._ball_tree.BallTree` | KNN, dense input |
| `sklearn.metrics._dist_metrics.EuclideanDistance64`, `ManhattanDistance64`, `ChebyshevDistance64` | KNN, dense input |
| `xgboost.core.Booster`, `xgboost.sklearn.XGBClassifier`, `xgboost.sklearn.XGBRegressor` | XGBoost |
| `scipy.sparse._csr.csr_matrix` | KNN and SVC when the pipeline output is sparse |

**Effective trust boundary.** skops also trusts numpy ufuncs and scikit-learn estimators by
default, so the allowlist alone is not the whole trust set. The loader therefore also checks
the loaded pipeline: every step's class must belong to an approved component set and match the
manifest.

**Rules**
1. skops only. `joblib`, `pickle`, `cloudpickle`, `dill`, `marshal` and `shelve` are banned in
   `backend/` and `ml_engine/` by a Ruff rule (TID251) with a test that proves the rule fires.
   `trusted=True` and trust derived from the loaded file are forbidden as well.
2. Verify on save: dump, require that the file's untrusted types are a subset of the
   allowlist, reload with the allowlist and compare predictions on a sample. Otherwise the job
   fails with `artifact_unsupported_type`, naming the types and the step that produced them.
   There is no fallback format.
3. Verify on load: SHA-256, library versions, load with the allowlist, then the structure check.
4. A CI compatibility gate runs the catalog-driven matrix: every algorithm option the catalog
   offers, in dense and sparse form where allowed, across the full preprocessing grid (4
   numeric imputers, 2 categorical imputers, one-hot, grouped one-hot and ordinal encoders, 4
   scalers). It asserts that predictions are identical after a round trip, that the allowlist
   equals the types actually needed, and that the negative cases are refused. A change to the
   catalog, the allowlist or the scikit-learn, XGBoost or skops versions re-runs it and needs
   an amendment to this record.

**Not offered until the gate covers them:** KNN Minkowski with p outside 1 and 2, other KNN
metrics, float32 input, sample weights, and XGBoost early stopping with evaluation sets.

## Consequences

- Artifacts are tied to library versions, so the manifest pins them and the loader refuses a
  mismatch.
- skops loads a 29 MB forest in 0.24 s against 0.07 s for joblib, so cold loads are cheap.
- KNN and SVC artifacts embed training rows. This matters for download size and privacy and is
  documented for users.

## Design evidence (scratch sandbox, Python 3.12.3, not repository verification)

- 497 pipelines across all 14 algorithms: 494 round-tripped with identical predictions, 3
  failed at scikit-learn fit (liblinear on multiclass), and none failed in serialization.
- A held-out run of 260 random estimator and preprocessing combinations loaded against the
  frozen allowlist without any unlisted type.
- 110 sparse-trained pipelines round-tripped identically, needed no type outside the
  allowlist, and predicted a single record correctly after the round trip.
- A pipeline using `numpy.log1p` loaded without an allowlist entry, while `numpy.load` and
  `os.getcwd` were flagged. A custom class and a lambda were refused at load, and the lambda
  dumped without error.

## Verification

CP1 verifies the import ban. The artifact module and the gate are verified in Phase 5.
