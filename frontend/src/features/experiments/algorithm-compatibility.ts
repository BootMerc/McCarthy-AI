export type MatrixFormat = "auto" | "dense" | "sparse"

export type AlgorithmCompatibilityRule = {
  algorithm: string
  sparseInput: "supported" | "conditional"
  options: string
  sparseRestrictions?: {
    option: keyof Omit<AlgorithmOptions, "algorithm">
    disallowedValues: readonly (string | boolean)[]
    message: (value: string | boolean) => string
  }[]
}

// This is the accepted, currently documented compatibility subset from ADR-0005.
// The complete estimator catalog and executable compatibility gate belong to Phase 5.
export const ALGORITHM_COMPATIBILITY_RULES: AlgorithmCompatibilityRule[] = [
  {
    algorithm: "Decision Tree",
    sparseInput: "supported",
    options: "All options tested accept sparse input.",
  },
  {
    algorithm: "Random Forest",
    sparseInput: "supported",
    options: "All options tested accept sparse input.",
  },
  {
    algorithm: "Gradient Boosting",
    sparseInput: "supported",
    options: "All options tested accept sparse input.",
  },
  {
    algorithm: "SVC",
    sparseInput: "supported",
    options: "All options tested accept sparse input.",
  },
  {
    algorithm: "Lasso",
    sparseInput: "supported",
    options: "All options tested accept sparse input.",
  },
  {
    algorithm: "Logistic Regression",
    sparseInput: "supported",
    options: "All options tested accept sparse input.",
  },
  {
    algorithm: "XGBoost",
    sparseInput: "supported",
    options: "All options tested accept sparse input.",
  },
  {
    algorithm: "KNN",
    sparseInput: "conditional",
    options:
      "With sparse input, algorithm must be auto or brute; chebyshev metric is not supported.",
    sparseRestrictions: [
      {
        option: "knnAlgorithm",
        disallowedValues: ["kd_tree", "ball_tree"],
        message: () =>
          "Sparse KNN input requires algorithm=auto or algorithm=brute.",
      },
      {
        option: "knnMetric",
        disallowedValues: ["chebyshev"],
        message: () =>
          "Sparse KNN input does not support the chebyshev metric.",
      },
    ],
  },
  {
    algorithm: "Linear Regression",
    sparseInput: "conditional",
    options: "positive=true is not supported with sparse input.",
    sparseRestrictions: [
      {
        option: "linearRegressionPositive",
        disallowedValues: [true],
        message: () =>
          "Sparse Linear Regression input does not support positive=true.",
      },
    ],
  },
  {
    algorithm: "Ridge",
    sparseInput: "conditional",
    options:
      "svd, cholesky, and saga solvers are not supported with sparse input.",
    sparseRestrictions: [
      {
        option: "ridgeSolver",
        disallowedValues: ["svd", "cholesky", "saga"],
        message: (value) =>
          `Sparse Ridge input does not support the ${value} solver.`,
      },
    ],
  },
]

export type AlgorithmOptions = {
  algorithm: string
  knnAlgorithm?: "auto" | "ball_tree" | "kd_tree" | "brute"
  knnMetric?: string
  linearRegressionPositive?: boolean
  ridgeSolver?: string
}

export function getSparseCompatibilityErrors(
  options: AlgorithmOptions,
  matrixFormat: MatrixFormat
): string[] {
  if (matrixFormat !== "sparse") return []
  const rule = ALGORITHM_COMPATIBILITY_RULES.find(
    (item) => item.algorithm === options.algorithm
  )
  if (!rule?.sparseRestrictions) return []

  return rule.sparseRestrictions.flatMap((restriction) => {
    const value = options[restriction.option]
    if (value === undefined || !restriction.disallowedValues.includes(value)) {
      return []
    }
    return [restriction.message(value)]
  })
}
