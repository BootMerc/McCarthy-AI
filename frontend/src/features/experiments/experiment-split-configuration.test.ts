import { describe, expect, it } from "vitest"

import {
  assessStratification,
  DEFAULT_SPLIT_CONFIGURATION,
  validateSplitConfiguration,
} from "@/features/experiments/experiment-split-configuration"
import { getSparseCompatibilityErrors } from "@/features/experiments/algorithm-compatibility"
import type { DatasetColumnProfile } from "@/features/datasets/datasets-api"

function target(
  overrides: Partial<DatasetColumnProfile> = {}
): DatasetColumnProfile {
  return {
    name: "outcome",
    type: "string",
    null_count: 0,
    distinct_count: 2,
    distinct_count_lower_bound: 2,
    examples: ["yes", "no"],
    ...overrides,
  }
}

describe("experiment split configuration", () => {
  it("uses a reproducible 70/30 train/test default without validation", () => {
    expect(DEFAULT_SPLIT_CONFIGURATION).toEqual({
      trainPercent: 70,
      validationPercent: 0,
      testPercent: 30,
      randomSeed: 42,
      stratify: true,
    })
  })

  it("requires all target classes to have at least two rows before stratifying", () => {
    expect(
      assessStratification(
        target({
          top_values: [
            { value: "yes", count: 8 },
            { value: "no", count: 2 },
          ],
        }),
        10
      ).status
    ).toBe("available")

    const unavailable = assessStratification(
      target({
        top_values: [
          { value: "yes", count: 9 },
          { value: "no", count: 1 },
        ],
      }),
      10
    )
    expect(unavailable.status).toBe("unavailable")
    expect(unavailable.reason).toContain("fewer than two rows")
  })

  it("does not infer stratification eligibility from incomplete bounded counts", () => {
    expect(
      assessStratification(
        target({ top_values: [{ value: "yes", count: 8 }] }),
        10
      ).status
    ).toBe("unknown")
  })

  it("accounts for missing target rows before assessing class-count completeness", () => {
    expect(
      assessStratification(
        target({
          null_count: 2,
          top_values: [
            { value: "yes", count: 5 },
            { value: "no", count: 3 },
          ],
        }),
        10
      ).status
    ).toBe("available")
  })

  it("validates split totals, non-empty train/test sets, and the random seed", () => {
    const eligible = {
      status: "available",
      reason: "All classes have enough rows.",
    } as const
    expect(
      validateSplitConfiguration(
        DEFAULT_SPLIT_CONFIGURATION,
        "classification",
        eligible
      )
    ).toEqual([])

    expect(
      validateSplitConfiguration(
        {
          ...DEFAULT_SPLIT_CONFIGURATION,
          trainPercent: 60,
          testPercent: 30,
          randomSeed: -1,
        },
        "classification",
        eligible
      )
    ).toEqual([
      "Training, validation, and test percentages must total 100%.",
      "Random seed must be a non-negative whole number.",
    ])
  })

  it("keeps random seeds within the range supported by the selected split", () => {
    const eligible = {
      status: "available",
      reason: "All classes have enough rows.",
    } as const

    expect(
      validateSplitConfiguration(
        { ...DEFAULT_SPLIT_CONFIGURATION, randomSeed: 4_294_967_296 },
        "classification",
        eligible
      )
    ).toContain("Random seed cannot exceed 4,294,967,295.")

    expect(
      validateSplitConfiguration(
        {
          ...DEFAULT_SPLIT_CONFIGURATION,
          validationPercent: 10,
          testPercent: 20,
          randomSeed: 4_294_967_295,
        },
        "classification",
        eligible
      )
    ).toContain(
      "Random seed cannot exceed 4,294,967,294 when validation is enabled."
    )
  })

  it("rejects stratification for regression and unavailable classification targets", () => {
    expect(
      validateSplitConfiguration(DEFAULT_SPLIT_CONFIGURATION, "regression", {
        status: "unknown",
        reason: "Not applicable.",
      })
    ).toContain("Stratification is available only for classification.")

    expect(
      validateSplitConfiguration(
        DEFAULT_SPLIT_CONFIGURATION,
        "classification",
        {
          status: "unavailable",
          reason: "A class has only one row.",
        }
      )
    ).toContain("A class has only one row.")
  })
})

describe("algorithm sparse compatibility metadata", () => {
  it("rejects KNN tree algorithms and chebyshev for sparse input", () => {
    expect(
      getSparseCompatibilityErrors(
        { algorithm: "KNN", knnAlgorithm: "kd_tree", knnMetric: "chebyshev" },
        "sparse"
      )
    ).toEqual([
      "Sparse KNN input requires algorithm=auto or algorithm=brute.",
      "Sparse KNN input does not support the chebyshev metric.",
    ])
  })

  it("rejects documented Linear Regression and Ridge sparse options", () => {
    expect(
      getSparseCompatibilityErrors(
        { algorithm: "Linear Regression", linearRegressionPositive: true },
        "sparse"
      )
    ).toContain(
      "Sparse Linear Regression input does not support positive=true."
    )
    expect(
      getSparseCompatibilityErrors(
        { algorithm: "Ridge", ridgeSolver: "svd" },
        "sparse"
      )
    ).toContain("Sparse Ridge input does not support the svd solver.")
  })

  it("does not apply sparse-only restrictions to dense or auto formats", () => {
    const options = { algorithm: "Ridge", ridgeSolver: "svd" }
    expect(getSparseCompatibilityErrors(options, "dense")).toEqual([])
    expect(getSparseCompatibilityErrors(options, "auto")).toEqual([])
  })
})
