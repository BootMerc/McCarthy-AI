import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { ExperimentAlgorithmStep } from "@/features/training/experiment-algorithm-step"
import {
  ALGORITHM_GUIDES,
  PARAMETER_GUIDANCE,
} from "@/features/training/experiment-algorithm-help"
import type { TrainingAlgorithm } from "@/features/training/training-api"

const logisticRegression: TrainingAlgorithm = {
  id: "logistic_regression",
  display_name: "Logistic Regression",
  task_type: "classification",
  available: true,
  unavailable_reason: null,
  parameters: [
    {
      name: "C",
      kind: "number",
      default: 1,
      description: "Inverse regularization strength.",
      choices: [],
      minimum: 0.00000001,
      maximum: 1_000_000,
      nullable: false,
    },
  ],
  sparse_supported: true,
  sparse_restrictions: [],
}

const decisionTree: TrainingAlgorithm = {
  id: "decision_tree_classifier",
  display_name: "Decision Tree Classifier",
  task_type: "classification",
  available: true,
  unavailable_reason: null,
  parameters: [
    {
      name: "criterion",
      kind: "choice",
      default: "gini",
      description: "Split quality measure.",
      choices: ["gini", "entropy", "log_loss"],
      minimum: null,
      maximum: null,
      nullable: false,
    },
  ],
  sparse_supported: true,
  sparse_restrictions: [],
}

function renderAlgorithmStep(algorithm: TrainingAlgorithm) {
  return render(
    <ExperimentAlgorithmStep
      algorithms={[algorithm]}
      selectedAlgorithmId={algorithm.id}
      parameters={{}}
      matrixFormat="dense"
      memoryEstimateBytes={1024}
      memoryBudgetBytes={2_684_354_560}
      submitting={false}
      error={null}
      onAlgorithmChange={vi.fn()}
      onParameterChange={vi.fn()}
      onSubmit={vi.fn()}
      onBack={vi.fn()}
    />
  )
}

describe("experiment estimator help", () => {
  it("provides a guide for every estimator in the backend catalog", () => {
    expect(Object.keys(ALGORITHM_GUIDES)).toHaveLength(14)
    expect(ALGORITHM_GUIDES).toHaveProperty("logistic_regression")
    expect(ALGORITHM_GUIDES).toHaveProperty("decision_tree_classifier")
    expect(ALGORITHM_GUIDES).toHaveProperty("xgboost_regressor")
    expect(
      Object.values(ALGORITHM_GUIDES).every(
        (guide) => guide.summary && guide.useWhen && guide.tradeOff
      )
    ).toBe(true)
  })

  it("provides practical guidance for every estimator parameter", () => {
    expect(Object.keys(PARAMETER_GUIDANCE)).toEqual(
      expect.arrayContaining([
        "C",
        "solver",
        "max_iter",
        "class_weight",
        "criterion",
        "max_depth",
        "min_samples_split",
        "min_samples_leaf",
        "n_estimators",
        "max_features",
        "bootstrap",
        "loss",
        "learning_rate",
        "subsample",
        "kernel",
        "degree",
        "gamma",
        "n_neighbors",
        "weights",
        "algorithm",
        "metric",
        "colsample_bytree",
        "reg_lambda",
        "fit_intercept",
        "positive",
        "alpha",
      ])
    )
  })

  it("explains the selected estimator and the meaning and range of a parameter", async () => {
    const user = userEvent.setup()
    renderAlgorithmStep(logisticRegression)

    await user.click(screen.getByRole("button", { name: "Estimator guide" }))
    expect(
      screen.getByText(/A linear classifier that estimates class probabilities/)
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Start here for a fast classification baseline/)
    ).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Help for C" }))
    expect(
      screen.getByText("Inverse regularization strength.")
    ).toBeInTheDocument()
    expect(
      screen.getByText(/a smaller C applies stronger regularization/)
    ).toBeInTheDocument()
    expect(screen.getByText("Catalog default:")).toBeInTheDocument()
    expect(screen.getByText("Allowed range:")).toBeInTheDocument()
  })

  it("explains the available meanings for choice parameters", async () => {
    const user = userEvent.setup()
    renderAlgorithmStep(decisionTree)

    await user.click(screen.getByRole("button", { name: "Help for criterion" }))
    expect(screen.getByText("Available values")).toBeInTheDocument()
    expect(
      screen.getByText(/Common classification split score/)
    ).toBeInTheDocument()
    expect(screen.getByText(/Information-gain split score/)).toBeInTheDocument()
  })
})
