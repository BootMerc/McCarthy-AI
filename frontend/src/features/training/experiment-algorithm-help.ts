import type { TrainingAlgorithmParameter } from "@/features/training/training-api"

export type AlgorithmGuide = {
  summary: string
  useWhen: string
  tradeOff: string
}

export const ALGORITHM_GUIDES: Record<string, AlgorithmGuide> = {
  logistic_regression: {
    summary:
      "A linear classifier that estimates class probabilities from a weighted combination of the input features.",
    useWhen:
      "Start here for a fast classification baseline, especially when relationships are roughly linear and you want coefficients that are easier to inspect.",
    tradeOff:
      "It will not discover complex nonlinear patterns by itself. Scale numeric features when their magnitudes differ substantially.",
  },
  decision_tree_classifier: {
    summary:
      "A sequence of feature-based rules that divides rows into increasingly specific groups and predicts a class at each leaf.",
    useWhen:
      "Use it when you want understandable decision rules or expect threshold effects and feature interactions.",
    tradeOff:
      "A deep tree can memorize the training data. Limit depth or increase the minimum samples per leaf to control overfitting.",
  },
  random_forest_classifier: {
    summary:
      "An ensemble of decision trees whose predictions are combined to reduce the instability of a single tree.",
    useWhen:
      "A strong general-purpose choice for tabular classification when patterns may be nonlinear and you do not need a single compact rule set.",
    tradeOff:
      "It is less interpretable and uses more memory than one tree. More trees generally increase training and prediction cost.",
  },
  gradient_boosting_classifier: {
    summary:
      "Builds shallow decision trees in sequence, with each new stage improving the mistakes left by the previous stages.",
    useWhen:
      "Try it for structured/tabular classification when you want to model nonlinear relationships and can tune the learning rate and number of stages.",
    tradeOff:
      "Training is sequential and can be slower than a random forest. Too many stages or overly complex trees can overfit.",
  },
  svc: {
    summary:
      "Finds a separating boundary with a large margin; kernels let that boundary represent nonlinear patterns.",
    useWhen:
      "Consider it for small-to-medium classification datasets with a clear margin between classes, including nonlinear patterns with an RBF kernel.",
    tradeOff:
      "Numeric features usually need scaling. Training can become expensive as the number of rows grows, and kernel choices affect model complexity.",
  },
  knn_classifier: {
    summary:
      "Predicts a class from the labels of the closest training rows in feature space.",
    useWhen:
      "Use it when nearby rows are expected to have similar outcomes and you want a simple, local-pattern baseline.",
    tradeOff:
      "Scale numeric features because distances depend on feature magnitudes. Prediction can be slow on large datasets and irrelevant features can distort distance.",
  },
  xgboost_classifier: {
    summary:
      "A gradient-boosted tree ensemble designed for efficient learning of nonlinear patterns and feature interactions in tabular data.",
    useWhen:
      "Consider it for tabular classification when you want a powerful boosted-tree model and are prepared to tune tree depth, learning rate, and sampling.",
    tradeOff:
      "It has more tuning choices than a simple baseline and requires the optional XGBoost package to be installed.",
  },
  linear_regression: {
    summary:
      "Fits a linear equation that predicts a numeric target from the selected features.",
    useWhen:
      "Use it as a fast regression baseline when a roughly linear relationship is plausible and you want coefficients that are straightforward to interpret.",
    tradeOff:
      "It does not automatically capture nonlinear patterns or interactions. Large outliers and strongly correlated features can affect the fitted coefficients.",
  },
  ridge_regression: {
    summary:
      "Linear regression with L2 regularization, which shrinks large coefficients toward zero rather than removing features outright.",
    useWhen:
      "Prefer it when a linear model is suitable but you have many or correlated features, or ordinary linear regression appears to overfit.",
    tradeOff:
      "Regularization introduces bias in exchange for more stable coefficients. Numeric features should generally be scaled before comparing coefficient penalties.",
  },
  lasso_regression: {
    summary:
      "Linear regression with L1 regularization, which can shrink some feature coefficients all the way to zero.",
    useWhen:
      "Try it when you expect only a subset of features to be useful and want a simpler, sparse linear model.",
    tradeOff:
      "With strongly correlated features, it may select one and discard another. Scale numeric features so the penalty is comparable across columns.",
  },
  decision_tree_regressor: {
    summary:
      "Learns a set of feature-based rules and predicts a numeric value from the leaf reached by each row.",
    useWhen:
      "Use it when the target may change at thresholds or depend on feature interactions, and you want rules that can be inspected.",
    tradeOff:
      "A deep tree can fit noise and produce unstable predictions. Control depth and minimum leaf size to improve generalization.",
  },
  random_forest_regressor: {
    summary:
      "Averages predictions from many decision trees trained with data and feature randomness.",
    useWhen:
      "A strong general-purpose choice for nonlinear tabular regression when you want a robust model without extensive feature scaling.",
    tradeOff:
      "The ensemble is harder to interpret and heavier than one tree. Increasing the number of trees costs more memory and compute.",
  },
  gradient_boosting_regressor: {
    summary:
      "Adds decision trees sequentially so each stage improves the remaining regression error.",
    useWhen:
      "Try it for structured/tabular regression where nonlinear patterns matter and you can tune learning rate, tree size, and number of stages.",
    tradeOff:
      "It trains sequentially. Lower learning rates usually need more stages, while overly complex trees or too many stages can overfit.",
  },
  xgboost_regressor: {
    summary:
      "An efficient gradient-boosted tree ensemble for learning nonlinear numeric predictions and feature interactions.",
    useWhen:
      "Consider it for tabular regression when you want a powerful boosted-tree model and can tune depth, learning rate, and row/feature sampling.",
    tradeOff:
      "It has more tuning choices than a simple baseline and requires the optional XGBoost package to be installed.",
  },
}

export const PARAMETER_GUIDANCE: Record<string, string> = {
  C: "Controls regularization strength in inverse form: a smaller C applies stronger regularization and usually gives a simpler model; a larger C allows a closer fit. Try a few values spaced on a logarithmic scale when underfitting or overfitting is suspected.",
  solver:
    "The numerical method used to fit the coefficients. Keep the default unless convergence, dataset size, or the matrix format gives you a reason to compare another supported method.",
  max_iter:
    "This is a safety limit on optimization steps, not a direct measure of model quality. Increase it when fitting stops before the solver converges; changing it will not fix a poorly suited model.",
  class_weight:
    "Use balanced weighting when classes are noticeably imbalanced and mistakes on the minority class matter. Keep None when class frequencies are representative or equal weighting is the intended objective; compare per-class metrics after training.",
  criterion:
    "This determines how a tree evaluates candidate splits. The default is a sensible starting point; compare alternatives when you have a specific metric preference or want to check whether split scoring changes validation performance.",
  max_depth:
    "Limits how many decisions a tree can make along one path. Smaller depths create simpler trees; deeper trees capture more interactions but can memorize noise. None removes this depth limit, so use it only when other stopping rules control growth.",
  min_samples_split:
    "Raise this value when a tree is making branches from very small groups. Larger values create fewer splits and can reduce overfitting; keep it low when the dataset is small and genuine local patterns matter.",
  min_samples_leaf:
    "Raise this value when leaf predictions are too specific or unstable. Requiring more rows per leaf smooths predictions; lower values preserve small groups but can fit noise.",
  n_estimators:
    "The number of trees or boosting stages. Add more when validation performance is still improving and compute allows it. For boosting, tune this together with learning_rate; for forests, gains usually level off as more trees are added.",
  max_features:
    "Controls how many input features are considered at each tree split. sqrt or log2 adds randomness and diversity between trees; None considers every feature. Start with the default and compare alternatives on validation data.",
  bootstrap:
    "When enabled, each forest tree is trained on a sample drawn with replacement. This adds variation between trees and is the usual random-forest setting; disable it only when you specifically want each tree to use the full training sample.",
  loss: "Chooses the objective the boosting model optimizes. For regression, squared_error focuses on squared deviations, absolute_error is less sensitive to extreme errors, huber blends both, and quantile targets a chosen conditional quantile. For classification, log_loss is the supported probabilistic objective.",
  learning_rate:
    "Sets how strongly each boosting stage changes the ensemble. Smaller values make learning more gradual and often need more estimators; larger values learn faster but can overshoot or overfit. Tune it together with n_estimators.",
  subsample:
    "The fraction of training rows used at each boosting stage. Values below 1 add stochastic regularization and may help overfitting; values near 1 use more of the data each stage. Lower fractions often need more stages.",
  kernel:
    "Chooses the shape of the SVC decision boundary. linear is a straight boundary; rbf handles flexible nonlinear boundaries; poly models polynomial interactions; sigmoid gives a sigmoid-shaped kernel. Start with rbf for nonlinear patterns or linear when a straight boundary is plausible.",
  degree:
    "The polynomial degree used only when kernel is poly. Higher degrees allow more complex boundaries and can overfit; this setting has no effect with linear, rbf, or sigmoid kernels.",
  gamma:
    "Controls how far each training point's influence reaches for kernels that use gamma. Larger values create more local, flexible boundaries; smaller values create smoother boundaries. scale adjusts to feature variance, while auto uses the feature count. This matters for rbf, poly, and sigmoid kernels.",
  n_neighbors:
    "The number of nearby training rows used to vote. Small values follow local detail but are more sensitive to noise; larger values smooth predictions but can miss small patterns. Compare a few values using held-out data.",
  weights:
    "uniform gives each neighbor an equal vote; distance gives closer neighbors more influence. Use distance weighting when proximity is meaningful and the closest examples should count more.",
  algorithm:
    "Selects how KNN searches for neighbors. auto lets the library choose; brute checks distances directly and is often suitable for sparse or high-dimensional data; ball_tree and kd_tree can help with suitable lower-dimensional dense data. The supported sparse restrictions still apply.",
  metric:
    "Defines what 'nearby' means. euclidean measures straight-line distance; manhattan sums coordinate differences; chebyshev uses the largest coordinate difference; minkowski is the general family and defaults to Euclidean distance here. Match the metric to how feature differences should be interpreted.",
  colsample_bytree:
    "The fraction of features sampled for each XGBoost tree. Lower values add diversity and can reduce overfitting when many features are available; higher values let each tree consider more information. Compare with validation performance.",
  reg_lambda:
    "L2 regularization on XGBoost leaf weights. Increase it when the model appears too complex or overfits; decrease it when predictions seem overly constrained. Tune gradually alongside tree depth and sampling.",
  fit_intercept:
    "Keep True for the usual linear model with a learned baseline offset. Set False only when the features are already centered appropriately or the problem's theory requires the prediction to pass through zero.",
  positive:
    "When True, constrains all fitted coefficients to be non-negative. Use it only when domain knowledge says every selected feature must have a non-negative effect; otherwise keep False. This option is not compatible with sparse input in this catalog.",
  alpha:
    "The regularization penalty strength. Larger alpha shrinks coefficients more; smaller alpha allows a closer fit. For Lasso, the penalty can set some coefficients to zero; for Ridge, it shrinks them without usually removing them. Scale numeric features before comparing penalties.",
}

const CHOICE_GUIDANCE: Record<string, Record<string, string>> = {
  criterion: {
    gini: "Common classification split score; a good general-purpose default.",
    entropy:
      "Information-gain split score; often gives results similar to Gini.",
    log_loss: "Log-loss-based classification split score.",
    squared_error:
      "Penalizes the squared difference between values; emphasizes larger errors.",
    friedman_mse:
      "A mean-squared-error split score using Friedman's improvement measure.",
    absolute_error:
      "Uses absolute deviations and is less sensitive to extreme target values, but can be slower.",
  },
  solver: {
    lbfgs:
      "A reliable general-purpose optimizer for many logistic-regression problems.",
    liblinear:
      "Can be useful for smaller datasets, especially binary classification.",
    "newton-cg": "A Newton-style optimizer for smooth objectives.",
    "newton-cholesky":
      "Can suit datasets with many rows and a moderate number of features; it uses more memory for the Hessian.",
    sag: "A stochastic average-gradient solver intended for larger datasets; feature scaling is important.",
    saga: "A stochastic solver that supports a broader set of regularized logistic-regression configurations.",
  },
  ridge_solver: {
    auto: "Lets Ridge choose a solver based on the data and requested operation.",
    svd: "A stable dense-data solver, but it does not support sparse matrices.",
    cholesky:
      "A direct dense linear-system solver; it does not support sparse matrices.",
    lsqr: "An iterative least-squares solver that can work with sparse matrices.",
    sparse_cg:
      "An iterative conjugate-gradient solver suitable for sparse systems.",
  },
  class_weight: {
    __null__: "No class reweighting; all classes use the standard objective.",
    balanced: "Automatically gives more weight to less frequent classes.",
  },
  max_features: {
    sqrt: "Consider the square root of the feature count at each split; a common classification default.",
    log2: "Consider the base-2 logarithm of the feature count at each split.",
    __null__: "Consider all available features at each split.",
  },
  loss: {
    log_loss: "Optimizes probabilistic classification performance.",
    squared_error:
      "Standard regression loss that penalizes large residuals more strongly.",
    absolute_error:
      "Less sensitive to extreme residuals, but can train more slowly.",
    huber:
      "Combines squared-error behavior for small residuals with reduced sensitivity to large residuals.",
    quantile:
      "Fits a selected conditional quantile rather than the conditional mean.",
  },
  kernel: {
    linear: "A straight separating boundary in the original feature space.",
    poly: "A polynomial boundary; use degree to control its polynomial order.",
    rbf: "A flexible nonlinear boundary and a common starting point for SVC.",
    sigmoid:
      "A sigmoid-shaped kernel; compare it empirically rather than assuming it will outperform RBF.",
  },
  gamma: {
    scale:
      "Sets gamma using feature count and variance; a good general starting point.",
    auto: "Sets gamma to the reciprocal of the number of features.",
  },
  weights: {
    uniform: "Every selected neighbor contributes equally to the vote.",
    distance: "Closer neighbors contribute more than farther neighbors.",
  },
  algorithm: {
    auto: "Let the library select a neighbor-search method.",
    ball_tree:
      "Tree-based neighbor search; suited to some lower-dimensional dense data.",
    kd_tree:
      "Tree-based neighbor search; suited to some lower-dimensional dense data.",
    brute:
      "Compute distances directly; a useful option for sparse or high-dimensional features.",
  },
  metric: {
    minkowski:
      "General distance family; with the catalog defaults this is Euclidean distance.",
    euclidean: "Straight-line distance between feature vectors.",
    manhattan: "Sum of absolute coordinate differences.",
    chebyshev: "The largest absolute difference across any one feature.",
  },
}

export function getChoiceGuidance(
  parameter: TrainingAlgorithmParameter,
  value: string | number | boolean | null,
  algorithmId?: string
) {
  const key = value === null ? "__null__" : String(value)
  const category =
    parameter.name === "solver" && algorithmId === "ridge_regression"
      ? "ridge_solver"
      : parameter.name
  return CHOICE_GUIDANCE[category]?.[key]
}
