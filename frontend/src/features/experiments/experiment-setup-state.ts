import type {
  ExperimentPreview,
  DatasetSummary,
} from "@/features/datasets/datasets-api"
import type { FeatureConfigurationMap } from "@/features/experiments/experiment-configuration"
import type { SplitConfiguration } from "@/features/experiments/experiment-split-configuration"
import type { AlgorithmParameterValue } from "@/features/training/experiment-algorithm-step"
import type { TrainingJobDetail } from "@/features/training/training-api"

export type ExperimentSetupSnapshot = NonNullable<
  TrainingJobDetail["experiment_setup"]
>

export type ExperimentSetupDraft = {
  datasetId: string
  datasetSummary: Pick<DatasetSummary, "id" | "name"> | null
  versionId: string
  taskType: "classification" | "regression"
  targetColumn: string
  featureConfigurations: FeatureConfigurationMap
  removeDuplicates: boolean
  splitConfiguration: SplitConfiguration
  matrixFormat: "auto" | "dense" | "sparse"
  algorithmId: string
  algorithmParameters: Record<string, AlgorithmParameterValue>
  preview: ExperimentPreview
}

export type ExperimentWizardLocationState = {
  experimentDraft?: ExperimentSetupDraft
  experimentSetup?: ExperimentSetupSnapshot
}
