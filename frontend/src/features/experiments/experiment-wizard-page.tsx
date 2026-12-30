import { useEffect, useRef, useState } from "react"
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronRight,
  Database,
  FileCheck2,
  FlaskConical,
  LoaderCircle,
  Target,
} from "lucide-react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useLocation, useNavigate } from "react-router"

import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  datasetErrorMessage,
  createExperimentPreview,
  formatCount,
  getDataset,
  getProfileColumns,
  listDatasets,
  type DatasetSummary,
  type DatasetVersion,
  type ExperimentPreview,
  type ExperimentPreviewRequest,
} from "@/features/datasets/datasets-api"
import { ExperimentColumnsStep } from "@/features/experiments/experiment-columns-step"
import { ExperimentSplitsStep } from "@/features/experiments/experiment-splits-step"
import { ExperimentPreviewStep } from "@/features/experiments/experiment-preview-step"
import { ExperimentAlgorithmStep } from "@/features/training/experiment-algorithm-step"
import type { AlgorithmParameterValue } from "@/features/training/experiment-algorithm-step"
import type {
  ExperimentSetupSnapshot,
  ExperimentWizardLocationState,
} from "@/features/experiments/experiment-setup-state"
import {
  createTrainingJob,
  getTrainingAlgorithmCatalog,
  trainingErrorMessage,
  type TrainingAlgorithm,
} from "@/features/training/training-api"
import {
  createDefaultFeatureConfigurations,
  isNumericFeature,
  validateFeatureConfigurations,
  type FeatureConfigurationMap,
} from "@/features/experiments/experiment-configuration"
import {
  DEFAULT_SPLIT_CONFIGURATION,
  assessStratification,
  validateSplitConfiguration,
  type SplitConfiguration,
} from "@/features/experiments/experiment-split-configuration"

const DATASET_PAGE_SIZE = 25
type WizardStep = 1 | 2 | 3 | 4 | 5 | 6 | 7
type TaskType = "classification" | "regression"
type DatasetOptionSummary = Pick<DatasetSummary, "id" | "name"> &
  Partial<Pick<DatasetSummary, "version_count">>

const steps = [
  { number: 1, title: "Dataset", description: "Choose a ready version" },
  { number: 2, title: "Task & target", description: "Define the prediction" },
  {
    number: 3,
    title: "Features & cleaning",
    description: "Select and prepare columns",
  },
  { number: 4, title: "Splits & checks", description: "Set data allocation" },
  { number: 5, title: "Review", description: "Check your draft" },
  { number: 6, title: "Preview", description: "Estimate prepared data" },
  { number: 7, title: "Train", description: "Choose an algorithm" },
] as const

function versionLabel(version: DatasetVersion) {
  const rows =
    version.row_count === null
      ? "row count unavailable"
      : `${formatCount(version.row_count)} rows`
  return `Version ${version.version_number} · ${version.original_filename} · ${rows}`
}

function restoreFeatureConfigurations(
  version: DatasetVersion,
  features: ExperimentSetupSnapshot["features"]
): FeatureConfigurationMap {
  const configurations = createDefaultFeatureConfigurations(
    getProfileColumns(version),
    version.row_count
  )
  for (const configuration of Object.values(configurations))
    configuration.included = false
  for (const feature of features) {
    if (!configurations[feature.column]) continue
    configurations[feature.column] = {
      included: true,
      missingStrategy: feature.missing_strategy,
      fillValue: feature.fill_value,
      encoding: feature.encoding,
      ordinalCategories: feature.ordinal_categories,
    }
  }
  return configurations
}

function StepMarker({
  number,
  title,
  description,
  active,
  complete,
  disabled,
  onClick,
}: {
  number: number
  title: string
  description: string
  active: boolean
  complete: boolean
  disabled: boolean
  onClick: () => void
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-current={active ? "step" : undefined}
      className={`flex min-w-0 flex-1 items-start gap-3 rounded-lg border p-3 text-left transition-colors ${active ? "border-primary/50 bg-primary/5" : "border-transparent bg-muted/40 hover:bg-muted"} disabled:cursor-not-allowed disabled:opacity-50`}
    >
      <span
        className={`grid size-8 shrink-0 place-items-center rounded-full text-xs font-semibold ${active ? "bg-primary text-primary-foreground" : complete ? "bg-emerald-600/15 text-emerald-700 dark:text-emerald-300" : "bg-background text-muted-foreground"}`}
      >
        {complete ? <Check className="size-4" aria-hidden="true" /> : number}
      </span>
      <span className="min-w-0 space-y-0.5">
        <span className="block text-sm font-medium">{title}</span>
        <span className="hidden text-xs text-muted-foreground sm:block">
          {description}
        </span>
      </span>
    </button>
  )
}

function FieldLabel({
  htmlFor,
  children,
}: {
  htmlFor: string
  children: string
}) {
  return (
    <label htmlFor={htmlFor} className="text-sm font-medium">
      {children}
    </label>
  )
}

export function ExperimentWizardPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const restoredLocationState =
    location.state as ExperimentWizardLocationState | null
  const restoredDraft = restoredLocationState?.experimentDraft
  const restoredSetup = restoredLocationState?.experimentSetup
  const [step, setStep] = useState<WizardStep>(
    restoredDraft ? 7 : restoredSetup ? 6 : 1
  )
  const [datasetOffset, setDatasetOffset] = useState(0)
  const [selectedDatasetId, setSelectedDatasetId] = useState(
    restoredDraft?.datasetId ?? restoredSetup?.dataset_id ?? ""
  )
  const [selectedDatasetSummary, setSelectedDatasetSummary] =
    useState<DatasetOptionSummary | null>(
      restoredDraft?.datasetSummary ??
        (restoredSetup
          ? { id: restoredSetup.dataset_id, name: restoredSetup.dataset_name }
          : null)
    )
  const [selectedVersionId, setSelectedVersionId] = useState(
    restoredDraft?.versionId ?? restoredSetup?.dataset_version_id ?? ""
  )
  const [taskType, setTaskType] = useState<TaskType | "">(
    restoredDraft?.taskType ?? restoredSetup?.task_type ?? ""
  )
  const [targetColumn, setTargetColumn] = useState(
    restoredDraft?.targetColumn ?? restoredSetup?.target_column ?? ""
  )
  const [featureConfigurations, setFeatureConfigurations] =
    useState<FeatureConfigurationMap>(
      restoredDraft?.featureConfigurations ?? {}
    )
  const [removeDuplicates, setRemoveDuplicates] = useState(
    restoredDraft?.removeDuplicates ?? restoredSetup?.remove_duplicates ?? false
  )
  const [splitConfiguration, setSplitConfiguration] =
    useState<SplitConfiguration>(
      restoredDraft?.splitConfiguration ??
        (restoredSetup
          ? {
              trainPercent: restoredSetup.train_percent,
              validationPercent: restoredSetup.validation_percent,
              testPercent: restoredSetup.test_percent,
              randomSeed: restoredSetup.random_seed,
              stratify: restoredSetup.stratify,
            }
          : DEFAULT_SPLIT_CONFIGURATION)
    )
  const [matrixFormat, setMatrixFormat] = useState<"auto" | "dense" | "sparse">(
    restoredDraft?.matrixFormat ?? restoredSetup?.matrix_format ?? "auto"
  )
  const [selectedAlgorithmId, setSelectedAlgorithmId] = useState(
    restoredDraft?.algorithmId ?? restoredSetup?.algorithm_id ?? ""
  )
  const [algorithmParameters, setAlgorithmParameters] = useState<
    Record<string, AlgorithmParameterValue>
  >(
    restoredDraft?.algorithmParameters ??
      restoredSetup?.algorithm_parameters ??
      {}
  )
  const [restoredPreview, setRestoredPreview] =
    useState<ExperimentPreview | null>(restoredDraft?.preview ?? null)

  const datasetsQuery = useQuery({
    queryKey: ["datasets", "list", datasetOffset],
    queryFn: () => listDatasets(DATASET_PAGE_SIZE, datasetOffset),
    staleTime: 30_000,
  })
  const datasetQuery = useQuery({
    queryKey: ["datasets", selectedDatasetId],
    queryFn: () => getDataset(selectedDatasetId),
    enabled: Boolean(selectedDatasetId),
    staleTime: 30_000,
  })

  const currentDatasetItems = datasetsQuery.data?.items ?? []
  const datasetOptions =
    selectedDatasetSummary &&
    !currentDatasetItems.some((dataset) => dataset.id === selectedDatasetId)
      ? [selectedDatasetSummary, ...currentDatasetItems]
      : currentDatasetItems
  const versions = datasetQuery.data?.versions ?? []
  const readyVersions = versions.filter((version) => version.status === "ready")
  const selectedVersion = readyVersions.find(
    (version) => version.id === selectedVersionId
  )
  const profileColumns = selectedVersion
    ? getProfileColumns(selectedVersion)
    : []
  const restoredSetupApplied = useRef(false)
  useEffect(() => {
    if (
      !restoredSetup ||
      restoredDraft ||
      restoredSetupApplied.current ||
      !selectedVersion
    ) {
      return
    }
    setFeatureConfigurations(
      restoreFeatureConfigurations(selectedVersion, restoredSetup.features)
    )
    restoredSetupApplied.current = true
  }, [restoredDraft, restoredSetup, selectedVersion])
  const targetColumns =
    taskType === "regression"
      ? profileColumns.filter((column) => isNumericFeature(column.type))
      : profileColumns
  const canContinueToTask = Boolean(
    selectedDatasetId &&
    datasetQuery.data?.id === selectedDatasetId &&
    selectedVersion?.status === "ready" &&
    profileColumns.length > 0
  )
  const canChooseFeatures = Boolean(
    canContinueToTask &&
    taskType &&
    targetColumns.some((column) => column.name === targetColumn)
  )
  const featureErrors = selectedVersion
    ? validateFeatureConfigurations(
        profileColumns,
        targetColumn,
        featureConfigurations
      )
    : ["Choose a ready dataset version first."]
  const selectedTarget = profileColumns.find(
    (column) => column.name === targetColumn
  )
  const stratification = assessStratification(
    selectedTarget,
    selectedVersion?.row_count ?? null
  )
  const splitErrors = taskType
    ? validateSplitConfiguration(splitConfiguration, taskType, stratification)
    : ["Choose a prediction task first."]
  const canReview =
    canChooseFeatures && featureErrors.length === 0 && splitErrors.length === 0
  const datasetName = datasetQuery.data?.name ?? selectedDatasetSummary?.name
  const currentPage = datasetsQuery.data
  const algorithmCatalogQuery = useQuery({
    queryKey: ["training", "algorithm-catalog"],
    queryFn: getTrainingAlgorithmCatalog,
    staleTime: 5 * 60_000,
    enabled: step === 7,
  })
  const taskAlgorithms = (algorithmCatalogQuery.data?.items ?? []).filter(
    (algorithm) => algorithm.task_type === taskType
  )
  const selectedAlgorithm =
    taskAlgorithms.find((algorithm) => algorithm.id === selectedAlgorithmId) ??
    taskAlgorithms.find((algorithm) => algorithm.available)

  function buildExperimentPayload(): ExperimentPreviewRequest {
    if (
      !taskType ||
      !selectedDatasetId ||
      !selectedVersionId ||
      !targetColumn
    ) {
      throw new Error("Complete the experiment setup before continuing.")
    }
    return {
      task_type: taskType,
      target_column: targetColumn,
      features: profileColumns
        .filter(
          (column) =>
            column.name !== targetColumn &&
            featureConfigurations[column.name]?.included
        )
        .map((column) => {
          const configuration = featureConfigurations[column.name]
          return {
            column: column.name,
            missing_strategy: configuration.missingStrategy,
            fill_value: configuration.fillValue,
            encoding: configuration.encoding,
            ordinal_categories: configuration.ordinalCategories,
          }
        }),
      remove_duplicates: removeDuplicates,
      train_percent: splitConfiguration.trainPercent,
      validation_percent: splitConfiguration.validationPercent,
      test_percent: splitConfiguration.testPercent,
      random_seed: splitConfiguration.randomSeed,
      stratify: splitConfiguration.stratify,
      matrix_format: matrixFormat,
    }
  }

  const previewMutation = useMutation({
    mutationFn: () => {
      return createExperimentPreview(
        selectedDatasetId,
        selectedVersionId,
        buildExperimentPayload()
      )
    },
  })
  const preview = previewMutation.data ?? restoredPreview
  const restoredSetupPreviewStarted = useRef(false)
  useEffect(() => {
    if (
      !restoredSetup ||
      restoredDraft ||
      restoredSetupPreviewStarted.current ||
      !selectedVersion ||
      !restoredSetupApplied.current ||
      Object.keys(featureConfigurations).length === 0
    ) {
      return
    }
    restoredSetupPreviewStarted.current = true
    previewMutation.mutate()
  }, [
    featureConfigurations,
    previewMutation,
    restoredDraft,
    restoredSetup,
    selectedVersion,
  ])
  const trainingMutation = useMutation({
    mutationFn: () => {
      if (!selectedAlgorithm || !preview) {
        throw new Error(
          "Build a preprocessing preview and choose an algorithm first."
        )
      }
      const parameters = Object.fromEntries(
        selectedAlgorithm.parameters.map((parameter) => [
          parameter.name,
          Object.prototype.hasOwnProperty.call(
            algorithmParameters,
            parameter.name
          )
            ? algorithmParameters[parameter.name]
            : parameter.default,
        ])
      )
      if (Object.values(parameters).some((value) => value === "")) {
        throw new Error(
          "Complete every estimator option before starting training."
        )
      }
      return createTrainingJob(selectedDatasetId, selectedVersionId, {
        ...buildExperimentPayload(),
        algorithm_id: selectedAlgorithm.id,
        algorithm_parameters: parameters,
      })
    },
    onSuccess: async (job) => {
      await queryClient.invalidateQueries({
        queryKey: ["training-jobs", "list"],
      })
      navigate(`/training-jobs/${job.id}`, {
        state: {
          experimentDraft: {
            datasetId: selectedDatasetId,
            datasetSummary: selectedDatasetSummary,
            versionId: selectedVersionId,
            taskType: taskType as TaskType,
            targetColumn,
            featureConfigurations,
            removeDuplicates,
            splitConfiguration,
            matrixFormat,
            algorithmId: selectedAlgorithm?.id ?? "",
            algorithmParameters,
            preview: preview as ExperimentPreview,
          },
        } satisfies ExperimentWizardLocationState,
      })
    },
  })

  function resetExperimentPreview() {
    setRestoredPreview(null)
    previewMutation.reset()
    trainingMutation.reset()
  }

  function handleDatasetChange(datasetId: string) {
    resetExperimentPreview()
    const summary = datasetOptions.find((dataset) => dataset.id === datasetId)
    setSelectedDatasetId(datasetId)
    setSelectedDatasetSummary(summary ?? null)
    setSelectedVersionId("")
    setTaskType("")
    setTargetColumn("")
    setStep(1)
  }

  function handleVersionChange(versionId: string) {
    resetExperimentPreview()
    setSelectedVersionId(versionId)
    setTaskType("")
    setTargetColumn("")
    const version = readyVersions.find((item) => item.id === versionId)
    setFeatureConfigurations(
      version
        ? createDefaultFeatureConfigurations(
            getProfileColumns(version),
            version.row_count
          )
        : {}
    )
    setRemoveDuplicates(false)
    setSplitConfiguration(DEFAULT_SPLIT_CONFIGURATION)
  }

  function handleTaskChange(nextTask: TaskType) {
    resetExperimentPreview()
    setTaskType(nextTask)
    setSelectedAlgorithmId("")
    setAlgorithmParameters({})
    setSplitConfiguration((current) => ({
      ...current,
      stratify: nextTask === "classification",
    }))
    if (
      nextTask === "regression" &&
      targetColumn &&
      !profileColumns.some(
        (column) =>
          column.name === targetColumn && isNumericFeature(column.type)
      )
    ) {
      setTargetColumn("")
    }
  }

  function goToStep(nextStep: WizardStep) {
    if (nextStep === 1) setStep(1)
    if (nextStep === 2 && canContinueToTask) setStep(2)
    if (nextStep === 3 && canChooseFeatures) setStep(3)
    if (nextStep === 4 && canChooseFeatures && featureErrors.length === 0)
      setStep(4)
    if (nextStep === 5 && canReview) setStep(5)
    if (nextStep === 6 && canReview) setStep(6)
    if (nextStep === 7 && canReview && preview) setStep(7)
  }

  return (
    <div className="mx-auto max-w-4xl space-y-7">
      <section className="space-y-2">
        <Link
          to="/experiments"
          className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="size-4" aria-hidden="true" /> Back to
          Experiments
        </Link>
        <div className="flex items-start gap-3">
          <div className="mt-1 grid size-10 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary">
            <FlaskConical className="size-5" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <p className="text-sm font-medium text-primary">New experiment</p>
            <h2 className="text-3xl font-semibold tracking-tight">
              Create New Project
            </h2>
            <p className="max-w-2xl text-sm leading-6 text-muted-foreground">
              Choose the data and prediction target for your experiment. Your
              selections stay in this wizard as you move between steps.
            </p>
          </div>
        </div>
      </section>

      <nav
        aria-label="Experiment setup steps"
        className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-7"
      >
        {steps.map((item) => (
          <StepMarker
            key={item.number}
            {...item}
            active={step === item.number}
            complete={step > item.number}
            disabled={
              (item.number === 2 && !canContinueToTask) ||
              (item.number === 3 && !canChooseFeatures) ||
              (item.number === 4 &&
                (!canChooseFeatures || featureErrors.length > 0)) ||
              (item.number === 5 && !canReview) ||
              (item.number === 6 && !canReview) ||
              (item.number === 7 && (!canReview || !preview))
            }
            onClick={() => goToStep(item.number)}
          />
        ))}
      </nav>

      {step === 1 && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="grid size-9 place-items-center rounded-lg bg-muted text-muted-foreground">
                <Database className="size-4" aria-hidden="true" />
              </div>
              <div className="space-y-1">
                <CardTitle>Choose your dataset</CardTitle>
                <CardDescription>
                  Only datasets in your account and versions that have finished
                  processing can be used.
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            {datasetsQuery.isPending ? (
              <div className="flex items-center gap-2 py-5 text-sm text-muted-foreground">
                <LoaderCircle className="size-4 animate-spin" /> Loading your
                datasets…
              </div>
            ) : datasetsQuery.isError ? (
              <p role="alert" className="text-sm text-destructive">
                {datasetErrorMessage(datasetsQuery.error)}
              </p>
            ) : currentPage && currentPage.total === 0 ? (
              <div className="rounded-lg border border-dashed bg-muted/20 px-5 py-8 text-center">
                <Database
                  className="mx-auto size-8 text-muted-foreground"
                  aria-hidden="true"
                />
                <h3 className="mt-3 font-semibold">No datasets available</h3>
                <p className="mx-auto mt-1 max-w-md text-sm text-muted-foreground">
                  Upload a CSV or Excel file first. Once processing finishes,
                  its ready version will appear here.
                </p>
                <Button asChild variant="outline" className="mt-4">
                  <Link to="/datasets">Open datasets</Link>
                </Button>
              </div>
            ) : (
              <>
                <div className="space-y-2">
                  <FieldLabel htmlFor="experiment-dataset">Dataset</FieldLabel>
                  <select
                    id="experiment-dataset"
                    value={selectedDatasetId}
                    onChange={(event) =>
                      handleDatasetChange(event.target.value)
                    }
                    className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20"
                  >
                    <option value="">Choose one of your datasets</option>
                    {datasetOptions.map((dataset) => (
                      <option key={dataset.id} value={dataset.id}>
                        {dataset.name}
                        {dataset.version_count === undefined
                          ? ""
                          : ` · ${dataset.version_count} version${dataset.version_count === 1 ? "" : "s"}`}
                      </option>
                    ))}
                  </select>
                  {currentPage && currentPage.total > DATASET_PAGE_SIZE && (
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>
                        Showing {datasetOffset + 1}–
                        {Math.min(
                          datasetOffset + currentPage.items.length,
                          currentPage.total
                        )}{" "}
                        of {currentPage.total}
                      </span>
                      <div className="flex gap-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={
                            datasetOffset === 0 || datasetsQuery.isFetching
                          }
                          onClick={() =>
                            setDatasetOffset(
                              Math.max(0, datasetOffset - DATASET_PAGE_SIZE)
                            )
                          }
                        >
                          Previous
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={
                            datasetOffset + DATASET_PAGE_SIZE >=
                              currentPage.total || datasetsQuery.isFetching
                          }
                          onClick={() =>
                            setDatasetOffset(datasetOffset + DATASET_PAGE_SIZE)
                          }
                        >
                          Next
                        </Button>
                      </div>
                    </div>
                  )}
                </div>

                {selectedDatasetId && (
                  <div className="space-y-2">
                    <FieldLabel htmlFor="experiment-version">
                      Dataset version
                    </FieldLabel>
                    {datasetQuery.isPending ? (
                      <p className="flex items-center gap-2 text-sm text-muted-foreground">
                        <LoaderCircle className="size-4 animate-spin" /> Loading
                        dataset versions…
                      </p>
                    ) : datasetQuery.isError ? (
                      <p role="alert" className="text-sm text-destructive">
                        {datasetErrorMessage(datasetQuery.error)}
                      </p>
                    ) : (
                      <>
                        <select
                          id="experiment-version"
                          value={selectedVersionId}
                          onChange={(event) =>
                            handleVersionChange(event.target.value)
                          }
                          className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20"
                        >
                          <option value="">Choose a ready version</option>
                          {readyVersions.map((version) => (
                            <option key={version.id} value={version.id}>
                              {versionLabel(version)}
                            </option>
                          ))}
                        </select>
                        {readyVersions.length === 0 ? (
                          <p className="text-xs text-muted-foreground">
                            This dataset has no ready versions yet. Queued,
                            processing, and failed versions cannot be selected.
                          </p>
                        ) : selectedVersion && profileColumns.length === 0 ? (
                          <p className="text-xs text-destructive">
                            This version does not contain a usable column
                            profile. Choose another ready version.
                          </p>
                        ) : selectedVersion ? (
                          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg bg-muted/40 px-3 py-2 text-xs text-muted-foreground">
                            <span>
                              {formatCount(selectedVersion.row_count)} rows
                            </span>
                            <span>
                              {profileColumns.length} profiled columns
                            </span>
                            <span>{selectedVersion.original_filename}</span>
                          </div>
                        ) : null}
                      </>
                    )}
                  </div>
                )}

                <div className="flex justify-end border-t pt-4">
                  <Button
                    type="button"
                    disabled={!canContinueToTask || datasetQuery.isFetching}
                    onClick={() => setStep(2)}
                  >
                    Continue <ArrowRight aria-hidden="true" />
                  </Button>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      )}

      {step === 2 && selectedVersion && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="grid size-9 place-items-center rounded-lg bg-muted text-muted-foreground">
                <Target className="size-4" aria-hidden="true" />
              </div>
              <div className="space-y-1">
                <CardTitle>Define your prediction task</CardTitle>
                <CardDescription>
                  Choose the kind of outcome you want the model to predict and
                  select its target column.
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="rounded-lg border bg-muted/30 px-4 py-3">
              <p className="text-xs font-medium text-muted-foreground">
                Selected dataset version
              </p>
              <p className="mt-1 text-sm font-medium">{datasetName}</p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {versionLabel(selectedVersion)}
              </p>
              <button
                type="button"
                className="mt-2 text-xs font-medium text-primary hover:underline"
                onClick={() => setStep(1)}
              >
                Change dataset version
              </button>
            </div>

            <fieldset className="space-y-3">
              <legend className="text-sm font-medium">Prediction task</legend>
              <div className="grid gap-3 sm:grid-cols-2">
                <label
                  className={`flex cursor-pointer gap-3 rounded-lg border p-4 transition-colors ${taskType === "classification" ? "border-primary bg-primary/5" : "hover:bg-muted/50"}`}
                >
                  <input
                    type="radio"
                    name="experiment-task"
                    value="classification"
                    checked={taskType === "classification"}
                    onChange={() => handleTaskChange("classification")}
                    className="mt-1 accent-primary"
                  />
                  <span className="space-y-1">
                    <span className="block text-sm font-medium">
                      Classification
                    </span>
                    <span className="block text-xs leading-5 text-muted-foreground">
                      Predict a category or class, such as churn, fraud, or a
                      customer segment.
                    </span>
                  </span>
                </label>
                <label
                  className={`flex cursor-pointer gap-3 rounded-lg border p-4 transition-colors ${taskType === "regression" ? "border-primary bg-primary/5" : "hover:bg-muted/50"}`}
                >
                  <input
                    type="radio"
                    name="experiment-task"
                    value="regression"
                    checked={taskType === "regression"}
                    onChange={() => handleTaskChange("regression")}
                    className="mt-1 accent-primary"
                  />
                  <span className="space-y-1">
                    <span className="block text-sm font-medium">
                      Regression
                    </span>
                    <span className="block text-xs leading-5 text-muted-foreground">
                      Predict a numeric value, such as revenue, price, or
                      delivery time.
                    </span>
                  </span>
                </label>
              </div>
            </fieldset>

            <div className="space-y-2">
              <FieldLabel htmlFor="experiment-target">Target column</FieldLabel>
              <select
                id="experiment-target"
                value={targetColumn}
                onChange={(event) => {
                  resetExperimentPreview()
                  setTargetColumn(event.target.value)
                }}
                disabled={!taskType || targetColumns.length === 0}
                className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <option value="">
                  {taskType
                    ? "Choose the column to predict"
                    : "Choose a prediction task first"}
                </option>
                {targetColumns.map((column) => (
                  <option key={column.name} value={column.name}>
                    {column.name} · {column.type}
                  </option>
                ))}
              </select>
              {taskType === "regression" && targetColumns.length === 0 ? (
                <p className="text-xs text-destructive">
                  No numeric columns are available in this version. Choose
                  classification or select a different dataset version.
                </p>
              ) : (
                <p className="text-xs text-muted-foreground">
                  {taskType === "regression"
                    ? "Regression targets must use a numeric column."
                    : taskType === "classification"
                      ? "Choose the column containing the class or category to predict."
                      : "The target is the value the model will learn to predict."}
                </p>
              )}
            </div>

            <div className="flex items-center justify-between border-t pt-4">
              <Button
                type="button"
                variant="outline"
                onClick={() => setStep(1)}
              >
                <ArrowLeft aria-hidden="true" /> Back
              </Button>
              <Button
                type="button"
                disabled={!canChooseFeatures}
                onClick={() => setStep(3)}
              >
                Review setup <ArrowRight aria-hidden="true" />
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {step === 3 && selectedVersion && taskType && targetColumn && (
        <div className="space-y-4">
          <ExperimentColumnsStep
            columns={profileColumns}
            rowCount={selectedVersion.row_count}
            targetColumn={targetColumn}
            configurations={featureConfigurations}
            onChange={(column, patch) => {
              resetExperimentPreview()
              setFeatureConfigurations((current) => ({
                ...current,
                [column]: { ...current[column], ...patch },
              }))
            }}
            removeDuplicates={removeDuplicates}
            onRemoveDuplicatesChange={(value) => {
              resetExperimentPreview()
              setRemoveDuplicates(value)
            }}
          />
          {featureErrors.length > 0 && (
            <div
              role="alert"
              className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive"
            >
              <p className="font-medium">Resolve these settings to continue:</p>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {featureErrors.map((error) => (
                  <li key={error}>{error}</li>
                ))}
              </ul>
            </div>
          )}
          <div className="flex items-center justify-between border-t pt-4">
            <Button type="button" variant="outline" onClick={() => setStep(2)}>
              <ArrowLeft aria-hidden="true" /> Back
            </Button>
            <Button
              type="button"
              disabled={featureErrors.length > 0}
              onClick={() => setStep(4)}
            >
              Review setup <ArrowRight aria-hidden="true" />
            </Button>
          </div>
        </div>
      )}

      {step === 4 && selectedVersion && taskType && targetColumn && (
        <div className="space-y-4">
          <ExperimentSplitsStep
            configuration={splitConfiguration}
            onChange={(patch) => {
              resetExperimentPreview()
              setSplitConfiguration((current) => ({ ...current, ...patch }))
            }}
            taskType={taskType}
            target={selectedTarget}
            rowCount={selectedVersion.row_count}
            stratification={stratification}
            selectedFeatures={profileColumns
              .filter(
                (column) =>
                  column.name !== targetColumn &&
                  featureConfigurations[column.name]?.included
              )
              .map((column) => column.name)}
          />
          {splitErrors.length > 0 && (
            <div
              role="alert"
              className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive"
            >
              <p className="font-medium">
                Resolve these split settings to continue:
              </p>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {splitErrors.map((error) => (
                  <li key={error}>{error}</li>
                ))}
              </ul>
            </div>
          )}
          <div className="flex items-center justify-between border-t pt-4">
            <Button type="button" variant="outline" onClick={() => setStep(3)}>
              <ArrowLeft aria-hidden="true" /> Back to features
            </Button>
            <Button
              type="button"
              disabled={!canReview}
              onClick={() => setStep(5)}
            >
              Review setup <ArrowRight aria-hidden="true" />
            </Button>
          </div>
        </div>
      )}

      {step === 5 && selectedVersion && taskType && targetColumn && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="grid size-9 place-items-center rounded-lg bg-emerald-600/10 text-emerald-700 dark:text-emerald-300">
                <FileCheck2 className="size-4" aria-hidden="true" />
              </div>
              <div className="space-y-1">
                <CardTitle>Review your experiment setup</CardTitle>
                <CardDescription>
                  Review the dataset, prediction task, selected features,
                  cleaning rules, and split configuration.
                </CardDescription>
              </div>
              <Badge variant="outline" className="ml-auto shrink-0">
                Draft
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            <dl className="divide-y rounded-lg border">
              <div className="grid gap-1 px-4 py-3 sm:grid-cols-[10rem_1fr] sm:gap-4">
                <dt className="text-xs text-muted-foreground">Dataset</dt>
                <dd className="text-sm font-medium">{datasetName}</dd>
              </div>
              <div className="grid gap-1 px-4 py-3 sm:grid-cols-[10rem_1fr] sm:gap-4">
                <dt className="text-xs text-muted-foreground">Version</dt>
                <dd className="text-sm font-medium">
                  {versionLabel(selectedVersion)}
                </dd>
              </div>
              <div className="grid gap-1 px-4 py-3 sm:grid-cols-[10rem_1fr] sm:gap-4">
                <dt className="text-xs text-muted-foreground">Task</dt>
                <dd className="text-sm font-medium">
                  {taskType === "classification"
                    ? "Classification"
                    : "Regression"}
                </dd>
              </div>
              <div className="grid gap-1 px-4 py-3 sm:grid-cols-[10rem_1fr] sm:gap-4">
                <dt className="text-xs text-muted-foreground">Target column</dt>
                <dd className="text-sm font-medium">{targetColumn}</dd>
              </div>
              <div className="grid gap-1 px-4 py-3 sm:grid-cols-[10rem_1fr] sm:gap-4">
                <dt className="text-xs text-muted-foreground">Features</dt>
                <dd className="text-sm font-medium">
                  {
                    profileColumns.filter(
                      (column) =>
                        column.name !== targetColumn &&
                        featureConfigurations[column.name]?.included
                    ).length
                  }{" "}
                  selected
                </dd>
              </div>
              <div className="grid gap-1 px-4 py-3 sm:grid-cols-[10rem_1fr] sm:gap-4">
                <dt className="text-xs text-muted-foreground">
                  Duplicate rows
                </dt>
                <dd className="text-sm font-medium">
                  {removeDuplicates ? "Remove before splitting" : "Keep"}
                </dd>
              </div>
              <div className="grid gap-1 px-4 py-3 sm:grid-cols-[10rem_1fr] sm:gap-4">
                <dt className="text-xs text-muted-foreground">Data split</dt>
                <dd className="text-sm font-medium">
                  {splitConfiguration.trainPercent}% train ·{" "}
                  {splitConfiguration.validationPercent}% validation ·{" "}
                  {splitConfiguration.testPercent}% test
                </dd>
              </div>
              <div className="grid gap-1 px-4 py-3 sm:grid-cols-[10rem_1fr] sm:gap-4">
                <dt className="text-xs text-muted-foreground">Random seed</dt>
                <dd className="text-sm font-medium">
                  {splitConfiguration.randomSeed}
                </dd>
              </div>
              {taskType === "classification" && (
                <div className="grid gap-1 px-4 py-3 sm:grid-cols-[10rem_1fr] sm:gap-4">
                  <dt className="text-xs text-muted-foreground">
                    Stratification
                  </dt>
                  <dd className="text-sm font-medium">
                    {splitConfiguration.stratify ? "Requested" : "Off"}
                    <span className="block text-xs font-normal text-muted-foreground">
                      {stratification.reason}
                    </span>
                  </dd>
                </div>
              )}
              {profileColumns
                .filter(
                  (column) =>
                    column.name !== targetColumn &&
                    featureConfigurations[column.name]?.included
                )
                .map((column) => {
                  const configuration = featureConfigurations[column.name]
                  return (
                    <div
                      key={column.name}
                      className="grid gap-1 px-4 py-3 sm:grid-cols-[10rem_1fr] sm:gap-4"
                    >
                      <dt className="text-xs text-muted-foreground">
                        {column.name}
                      </dt>
                      <dd className="text-sm">
                        {configuration.missingStrategy.replaceAll("_", " ")}
                        {!isNumericFeature(column.type) && (
                          <>
                            {" · "}
                            {configuration.encoding.replaceAll("_", " ")}
                          </>
                        )}
                        {configuration.encoding === "ordinal" &&
                          configuration.ordinalCategories.length > 0 && (
                            <span className="block text-xs text-muted-foreground">
                              Order:{" "}
                              {configuration.ordinalCategories.join(" → ")}
                            </span>
                          )}
                      </dd>
                    </div>
                  )
                })}
            </dl>

            <div className="rounded-lg border border-dashed bg-muted/30 p-4">
              <p className="text-sm font-medium">
                Your experiment configuration is ready for the next step.
              </p>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">
                This is a client-side draft only. Dataset-level cleaning runs
                before splitting; preprocessing is fitted on training rows only
                and reused for validation/test. Leakage checks are performed on
                training rows only. This review does not save an experiment or
                start a training job.
              </p>
            </div>

            <div className="flex items-center justify-between border-t pt-4">
              <Button
                type="button"
                variant="outline"
                onClick={() => setStep(4)}
              >
                <ArrowLeft aria-hidden="true" /> Edit splits & checks
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => setStep(3)}
              >
                Edit features & cleaning
              </Button>
              <Button
                type="button"
                onClick={() => setStep(6)}
                disabled={!canReview}
              >
                Build preprocessing preview <ArrowRight aria-hidden="true" />
              </Button>
              <Button asChild variant="outline">
                <Link to="/experiments">
                  Return to Experiments <ChevronRight aria-hidden="true" />
                </Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {step === 6 && selectedVersion && taskType && targetColumn && (
        <div className="space-y-4">
          <ExperimentPreviewStep
            matrixFormat={matrixFormat}
            onMatrixFormatChange={(value) => {
              setMatrixFormat(value)
              resetExperimentPreview()
            }}
            preview={preview ?? undefined}
            loading={previewMutation.isPending}
            error={
              previewMutation.error
                ? datasetErrorMessage(previewMutation.error)
                : null
            }
            onGenerate={() => previewMutation.mutate()}
            onBack={() => setStep(5)}
          />
          {preview && (
            <div className="flex justify-end">
              <Button type="button" onClick={() => setStep(7)}>
                Choose algorithm <ArrowRight aria-hidden="true" />
              </Button>
            </div>
          )}
        </div>
      )}

      {step === 7 &&
        selectedVersion &&
        taskType &&
        targetColumn &&
        (algorithmCatalogQuery.isPending ? (
          <Card>
            <CardContent className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
              <LoaderCircle
                className="size-4 animate-spin"
                aria-hidden="true"
              />
              Loading the supported estimator catalog…
            </CardContent>
          </Card>
        ) : algorithmCatalogQuery.isError ? (
          <Card>
            <CardContent className="space-y-3 py-6">
              <p role="alert" className="text-sm text-destructive">
                {trainingErrorMessage(algorithmCatalogQuery.error)}
              </p>
              <Button
                type="button"
                variant="outline"
                onClick={() => void algorithmCatalogQuery.refetch()}
              >
                Retry catalog
              </Button>
            </CardContent>
          </Card>
        ) : (
          <ExperimentAlgorithmStep
            algorithms={taskAlgorithms}
            selectedAlgorithmId={selectedAlgorithm?.id ?? ""}
            parameters={algorithmParameters}
            matrixFormat={preview?.matrix_format ?? "dense"}
            memoryEstimateBytes={Number(
              preview?.memory_estimate.selected_bytes ?? 0
            )}
            memoryBudgetBytes={Number(
              preview?.memory_estimate.budget_bytes ?? 0
            )}
            submitting={trainingMutation.isPending}
            error={
              trainingMutation.error
                ? trainingErrorMessage(trainingMutation.error)
                : null
            }
            onAlgorithmChange={(algorithm: TrainingAlgorithm) => {
              setSelectedAlgorithmId(algorithm.id)
              setAlgorithmParameters(
                Object.fromEntries(
                  algorithm.parameters.map((parameter) => [
                    parameter.name,
                    parameter.default,
                  ])
                )
              )
              trainingMutation.reset()
            }}
            onParameterChange={(name, value) => {
              setAlgorithmParameters((current) => ({
                ...current,
                [name]: value,
              }))
              trainingMutation.reset()
            }}
            onSubmit={() => trainingMutation.mutate()}
            onBack={() => setStep(6)}
          />
        ))}
    </div>
  )
}
