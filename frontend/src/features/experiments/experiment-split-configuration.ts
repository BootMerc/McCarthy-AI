import type { DatasetColumnProfile } from "@/features/datasets/datasets-api"

export type SplitConfiguration = {
  trainPercent: number
  validationPercent: number
  testPercent: number
  randomSeed: number
  stratify: boolean
}

export type StratificationAssessment = {
  status: "available" | "unavailable" | "unknown"
  reason: string
}

export const DEFAULT_SPLIT_CONFIGURATION: SplitConfiguration = {
  trainPercent: 70,
  validationPercent: 0,
  testPercent: 30,
  randomSeed: 42,
  stratify: true,
}

export function assessStratification(
  target: DatasetColumnProfile | undefined,
  rowCount: number | null
): StratificationAssessment {
  if (!target || rowCount === null || !target.top_values?.length) {
    return {
      status: "unknown",
      reason:
        "Class counts are not available in the bounded profile. The preparation check must verify every class has at least two rows.",
    }
  }

  const knownCounts = target.top_values.map((item) => item.count)
  const expectedTargetRows = Math.max(0, rowCount - target.null_count)
  const countsAreComplete =
    knownCounts.reduce((sum, count) => sum + count, 0) === expectedTargetRows
  const singleton = target.top_values.find((item) => item.count < 2)

  if (singleton) {
    return {
      status: "unavailable",
      reason: `Class “${singleton.value}” has fewer than two rows. Stratification is unavailable until the data or target is changed.`,
    }
  }

  if (!countsAreComplete) {
    return {
      status: "unknown",
      reason:
        "The profile contains only bounded class counts. The preparation check must verify every class has at least two rows.",
    }
  }

  return {
    status: "available",
    reason: "Every profiled target class has at least two rows.",
  }
}

export function validateSplitConfiguration(
  configuration: SplitConfiguration,
  taskType: "classification" | "regression",
  stratification: StratificationAssessment
): string[] {
  const errors: string[] = []
  const { trainPercent, validationPercent, testPercent, randomSeed, stratify } =
    configuration
  const percentages = [trainPercent, validationPercent, testPercent]

  if (percentages.some((value) => !Number.isFinite(value) || value < 0)) {
    errors.push("Split percentages must be finite, non-negative numbers.")
  } else {
    if (trainPercent <= 0) errors.push("Training data must be greater than 0%.")
    if (testPercent <= 0) errors.push("Test data must be greater than 0%.")
    if (
      Math.abs(trainPercent + validationPercent + testPercent - 100) > 0.001
    ) {
      errors.push("Training, validation, and test percentages must total 100%.")
    }
  }

  if (!Number.isSafeInteger(randomSeed) || randomSeed < 0) {
    errors.push("Random seed must be a non-negative whole number.")
  } else {
    const maximumSeed = validationPercent > 0 ? 4_294_967_294 : 4_294_967_295
    if (randomSeed > maximumSeed) {
      errors.push(
        validationPercent > 0
          ? "Random seed cannot exceed 4,294,967,294 when validation is enabled."
          : "Random seed cannot exceed 4,294,967,295."
      )
    }
  }
  if (taskType === "regression" && stratify) {
    errors.push("Stratification is available only for classification.")
  }
  if (
    taskType === "classification" &&
    stratify &&
    stratification.status === "unavailable"
  ) {
    errors.push(stratification.reason)
  }
  return errors
}
