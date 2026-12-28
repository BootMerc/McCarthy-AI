import { useQuery } from "@tanstack/react-query"
import { ArrowLeft, GitCompare, LoaderCircle } from "lucide-react"
import { Link, useSearchParams } from "react-router"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  compareTrainingJobs,
  comparisonErrorMessage,
  type ExperimentComparison,
} from "@/features/training/training-api"

type ComparisonRun = ExperimentComparison["runs"][number]
type PartitionName = "test" | "train" | "validation"

const classificationMetrics = [
  "accuracy",
  "precision_macro",
  "recall_macro",
  "f1_macro",
  "roc_auc",
  "roc_auc_ovr_macro",
]

const regressionMetrics = ["mae", "mse", "rmse", "r2"]

const metricLabels: Record<string, string> = {
  accuracy: "Accuracy",
  precision_macro: "Macro precision",
  recall_macro: "Macro recall",
  f1_macro: "Macro F1",
  roc_auc: "ROC AUC",
  roc_auc_ovr_macro: "ROC AUC (one-vs-rest)",
  mae: "Mean absolute error",
  mse: "Mean squared error",
  rmse: "Root mean squared error",
  r2: "R² score",
}

function algorithmLabel(value: string) {
  return value
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ")
}

function formatDate(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return "Unknown date"
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date)
}

function formatNumber(value: number) {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 4 }).format(
    value
  )
}

function formatParameter(value: string | number | boolean | null) {
  if (value === null) return "None"
  if (typeof value === "boolean") return value ? "Yes" : "No"
  return String(value)
}

function isValidRunSelection(jobIds: string[]) {
  return (
    jobIds.length >= 2 &&
    jobIds.length <= 4 &&
    new Set(jobIds).size === jobIds.length &&
    jobIds.every((id) =>
      /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
        id
      )
    )
  )
}

function ComparisonMetricTable({
  runs,
  partition,
  taskType,
}: {
  runs: ComparisonRun[]
  partition: PartitionName
  taskType: "classification" | "regression"
}) {
  const metricOrder =
    taskType === "classification" ? classificationMetrics : regressionMetrics
  const metrics = new Set(
    runs.flatMap((run) => Object.keys(run.partitions[partition]?.metrics ?? {}))
  )
  const metricKeys = [
    ...metricOrder.filter((metric) => metrics.has(metric)),
    ...[...metrics].filter((metric) => !metricOrder.includes(metric)).sort(),
  ]

  if (metricKeys.length === 0) {
    return (
      <p className="rounded-lg bg-muted/40 p-4 text-sm text-muted-foreground">
        No {partition} metrics were saved for these runs.
      </p>
    )
  }

  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full min-w-[38rem] text-left text-sm">
        <thead className="bg-muted/60 text-xs text-muted-foreground">
          <tr>
            <th scope="col" className="w-48 px-3 py-3 font-medium">
              Metric
            </th>
            {runs.map((run, index) => (
              <th key={run.id} scope="col" className="min-w-36 px-3 py-3">
                <span className="block font-semibold text-foreground">
                  Run {index + 1} · {algorithmLabel(run.algorithm_id)}
                </span>
                <span className="mt-1 block font-normal">
                  {run.partitions[partition]
                    ? `${formatNumber(run.partitions[partition].rows)} rows`
                    : "Partition unavailable"}
                </span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {metricKeys.map((metric) => (
            <tr key={metric}>
              <th scope="row" className="px-3 py-3 font-medium">
                {metricLabels[metric] ?? metric.replaceAll("_", " ")}
              </th>
              {runs.map((run) => {
                const value = run.partitions[partition]?.metrics[metric]
                return (
                  <td key={run.id} className="px-3 py-3 tabular-nums">
                    {typeof value === "number" && Number.isFinite(value) ? (
                      <span className="font-semibold">
                        {formatNumber(value)}
                      </span>
                    ) : (
                      <span
                        className="text-muted-foreground"
                        aria-label="Not available"
                      >
                        —
                      </span>
                    )}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function RunConfiguration({
  run,
  index,
}: {
  run: ComparisonRun
  index: number
}) {
  const parameters = Object.entries(run.algorithm_parameters).sort(([a], [b]) =>
    a.localeCompare(b)
  )

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="text-base">
              Run {index + 1} · {algorithmLabel(run.algorithm_id)}
            </CardTitle>
            <CardDescription className="mt-1">
              Completed {formatDate(run.completed_at)}
            </CardDescription>
          </div>
          <Badge variant="outline">{run.matrix_format} matrix</Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-5">
        <section className="space-y-2">
          <h4 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
            Estimator parameters
          </h4>
          {parameters.length > 0 ? (
            <dl className="grid gap-x-4 gap-y-2 sm:grid-cols-2">
              {parameters.map(([name, value]) => (
                <div
                  key={name}
                  className="flex min-w-0 items-baseline justify-between gap-3 border-b border-border/60 pb-2 text-sm"
                >
                  <dt className="truncate text-muted-foreground">{name}</dt>
                  <dd className="text-right font-medium break-all tabular-nums">
                    {formatParameter(value)}
                  </dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="text-sm text-muted-foreground">
              No estimator parameters were recorded.
            </p>
          )}
        </section>

        <section className="space-y-2">
          <h4 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
            Features and preprocessing
          </h4>
          {run.features.length > 0 ? (
            <div className="overflow-x-auto rounded-lg border">
              <table className="w-full min-w-[34rem] text-left text-xs">
                <thead className="bg-muted/60 text-muted-foreground">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-medium">
                      Feature
                    </th>
                    <th scope="col" className="px-3 py-2 font-medium">
                      Missing values
                    </th>
                    <th scope="col" className="px-3 py-2 font-medium">
                      Encoding
                    </th>
                    <th scope="col" className="px-3 py-2 font-medium">
                      Fill value
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {run.features.map((feature) => (
                    <tr key={feature.column}>
                      <th scope="row" className="px-3 py-2 font-medium">
                        {feature.column}
                      </th>
                      <td className="px-3 py-2">
                        {feature.missing_strategy.replaceAll("_", " ")}
                      </td>
                      <td className="px-3 py-2">
                        {feature.encoding.replaceAll("_", " ")}
                      </td>
                      <td className="px-3 py-2">{feature.fill_value}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">
              No feature configuration was recorded.
            </p>
          )}
          {run.features.some(
            (feature) => feature.ordinal_categories.length > 0
          ) && (
            <div className="space-y-1 text-xs text-muted-foreground">
              {run.features
                .filter((feature) => feature.ordinal_categories.length > 0)
                .map((feature) => (
                  <p key={feature.column}>
                    <span className="font-medium text-foreground">
                      {feature.column}
                    </span>
                    {": "}
                    {feature.ordinal_categories.join(" → ")}
                  </p>
                ))}
            </div>
          )}
        </section>
      </CardContent>
    </Card>
  )
}

function ComparisonSelectionError({ message }: { message: string }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Comparison unavailable</CardTitle>
        <CardDescription>
          The selected runs could not be compared.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <p role="alert" className="text-sm text-destructive">
          {message}
        </p>
        <Button asChild variant="outline">
          <Link to="/experiments">
            <ArrowLeft aria-hidden="true" /> Back to experiments
          </Link>
        </Button>
      </CardContent>
    </Card>
  )
}

export function ExperimentComparisonPage() {
  const [searchParams] = useSearchParams()
  const jobIds = (searchParams.get("runs") ?? "").split(",").filter(Boolean)
  const validSelection = isValidRunSelection(jobIds)
  const comparisonQuery = useQuery({
    queryKey: ["training-jobs", "comparison", jobIds],
    queryFn: () => compareTrainingJobs(jobIds),
    enabled: validSelection,
    retry: false,
  })

  if (!validSelection) {
    return (
      <ComparisonSelectionError message="A comparison link must contain two to four distinct valid experiment run IDs. Return to your experiment history and select the runs again." />
    )
  }

  if (comparisonQuery.isPending) {
    return (
      <Card>
        <CardContent
          className="flex items-center gap-3 py-10 text-sm text-muted-foreground"
          role="status"
        >
          <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
          Preparing your experiment comparison…
        </CardContent>
      </Card>
    )
  }

  if (comparisonQuery.isError) {
    return (
      <ComparisonSelectionError
        message={comparisonErrorMessage(comparisonQuery.error)}
      />
    )
  }

  const comparison = comparisonQuery.data
  const { context, runs } = comparison
  const hasTrain = runs.some((run) => run.partitions.train)
  const hasValidation = runs.some((run) => run.partitions.validation)

  return (
    <div className="space-y-7">
      <section className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <p className="text-sm font-medium text-primary">Model workspace</p>
          <h2 className="text-3xl font-semibold tracking-tight">
            Experiment comparison
          </h2>
          <p className="max-w-2xl text-sm leading-6 text-muted-foreground">
            Compare {runs.length} completed {context.task_type} runs evaluated
            against the same data and split.
          </p>
        </div>
        <Button asChild variant="outline">
          <Link to="/experiments">
            <ArrowLeft aria-hidden="true" /> Back to experiments
          </Link>
        </Button>
      </section>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <GitCompare className="size-4 text-primary" aria-hidden="true" />
            <CardTitle>Shared evaluation context</CardTitle>
          </div>
          <CardDescription>
            These conditions are identical across all runs, so their evaluation
            results can be compared.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div className="space-y-1">
            <p className="text-xs text-muted-foreground">Dataset</p>
            <p className="text-sm font-semibold">{context.dataset_name}</p>
            <p className="font-mono text-[11px] break-all text-muted-foreground">
              Version {context.dataset_version_id}
            </p>
          </div>
          <div className="space-y-1">
            <p className="text-xs text-muted-foreground">Prediction target</p>
            <p className="text-sm font-semibold">{context.target_column}</p>
            <Badge variant="outline" className="capitalize">
              {context.task_type}
            </Badge>
          </div>
          <div className="space-y-1">
            <p className="text-xs text-muted-foreground">Data split</p>
            <p className="text-sm font-semibold">
              {context.train_percent}% train · {context.validation_percent}%
              validation · {context.test_percent}% test
            </p>
          </div>
          <div className="space-y-1">
            <p className="text-xs text-muted-foreground">Random seed</p>
            <p className="text-sm font-semibold tabular-nums">
              {context.random_seed}
            </p>
          </div>
          <div className="space-y-1">
            <p className="text-xs text-muted-foreground">Evaluation settings</p>
            <p className="text-sm font-medium">
              Stratification {context.stratify ? "on" : "off"} · Duplicate
              removal {context.remove_duplicates ? "on" : "off"}
            </p>
          </div>
          <div className="space-y-1">
            <p className="text-xs text-muted-foreground">
              Rows removed before splitting
            </p>
            <p className="text-sm font-medium">
              {context.drop_rows_columns.length > 0
                ? context.drop_rows_columns.join(", ")
                : "None"}
            </p>
          </div>
        </CardContent>
      </Card>

      <section className="space-y-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-lg font-semibold">Test-set metrics</h3>
            <Badge>Primary comparison</Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            Held-out test results are the primary basis for comparing model
            performance.
          </p>
        </div>
        <Card>
          <CardContent className="pt-6">
            <ComparisonMetricTable
              runs={runs}
              partition="test"
              taskType={context.task_type}
            />
          </CardContent>
        </Card>
      </section>

      {(hasTrain || hasValidation) && (
        <section className="space-y-3">
          <div>
            <h3 className="text-lg font-semibold">
              Training and validation metrics
            </h3>
            <p className="text-sm text-muted-foreground">
              Supporting context only. These values do not replace missing test
              metrics.
            </p>
          </div>
          {hasTrain && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Training partition</CardTitle>
              </CardHeader>
              <CardContent>
                <ComparisonMetricTable
                  runs={runs}
                  partition="train"
                  taskType={context.task_type}
                />
              </CardContent>
            </Card>
          )}
          {hasValidation && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">
                  Validation partition
                </CardTitle>
              </CardHeader>
              <CardContent>
                <ComparisonMetricTable
                  runs={runs}
                  partition="validation"
                  taskType={context.task_type}
                />
              </CardContent>
            </Card>
          )}
        </section>
      )}

      {!hasTrain && !hasValidation && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">
              No training or validation metrics
            </CardTitle>
            <CardDescription>
              These runs contain test-set evaluation results only. The test
              metrics above remain the primary comparison.
            </CardDescription>
          </CardHeader>
        </Card>
      )}

      <section className="space-y-3">
        <div>
          <h3 className="text-lg font-semibold">Configuration differences</h3>
          <p className="text-sm text-muted-foreground">
            Estimator, parameters, feature selection and preprocessing can
            differ between comparable runs.
          </p>
        </div>
        <div className="grid gap-4 xl:grid-cols-2">
          {runs.map((run, index) => (
            <RunConfiguration key={run.id} run={run} index={index} />
          ))}
        </div>
      </section>
    </div>
  )
}
