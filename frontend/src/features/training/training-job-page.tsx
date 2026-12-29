import { lazy, Suspense, useEffect, type ReactNode } from "react"
import {
  ArrowLeft,
  CheckCircle2,
  CircleAlert,
  Clock3,
  Cpu,
  LoaderCircle,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from "lucide-react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useLocation, useParams } from "react-router"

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
  cancelTrainingJob,
  getTrainingJob,
  getTrainingJobLogs,
  trainingErrorMessage,
  type TrainingJobDetail,
  type TrainingJobLog,
} from "@/features/training/training-api"
import type { ExperimentWizardLocationState } from "@/features/experiments/experiment-setup-state"

type JsonRecord = Record<string, unknown>
type ChartPoint = Record<string, number>

const TrainingResultCharts = lazy(() =>
  import("@/features/training/training-result-charts").then((module) => ({
    default: module.TrainingResultCharts,
  }))
)

function asRecord(value: unknown): JsonRecord | null {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as JsonRecord)
    : null
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null
}

function asPoints(value: unknown): ChartPoint[] {
  if (!Array.isArray(value)) return []
  return value.filter((item): item is ChartPoint => {
    const record = asRecord(item)
    return (
      record !== null &&
      Object.values(record).every(
        (entry) => typeof entry === "number" && Number.isFinite(entry)
      )
    )
  })
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  const units = ["KiB", "MiB", "GiB", "TiB"]
  let value = bytes / 1024
  let unit = units[0]
  for (let index = 0; value >= 1024 && index < units.length - 1; index += 1) {
    value /= 1024
    unit = units[index + 1]
  }
  return `${new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 }).format(value)} ${unit}`
}

function formatCount(value: number) {
  return new Intl.NumberFormat().format(value)
}

function formatDuration(seconds: number) {
  if (!Number.isFinite(seconds) || seconds < 0) return "—"
  if (seconds < 60) return `${seconds.toFixed(1)}s`
  const minutes = Math.floor(seconds / 60)
  const remainingSeconds = Math.floor(seconds % 60)
  return `${minutes}m ${remainingSeconds}s`
}

function formatDate(value: string | null) {
  if (!value) return "—"
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return "—"
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date)
}

function algorithmLabel(value: string) {
  return value
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ")
}

function statusVariant(status: TrainingJobDetail["status"]) {
  if (status === "succeeded") return "default" as const
  if (status === "failed") return "destructive" as const
  if (status === "cancelled") return "outline" as const
  return "secondary" as const
}

function statusIcon(status: TrainingJobDetail["status"]) {
  if (status === "succeeded")
    return <CheckCircle2 className="size-4" aria-hidden="true" />
  if (status === "failed")
    return <CircleAlert className="size-4" aria-hidden="true" />
  if (status === "cancelled")
    return <XCircle className="size-4" aria-hidden="true" />
  return <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
}

function MetricValue({ value }: { value: number }) {
  return (
    <span className="font-semibold tabular-nums">
      {new Intl.NumberFormat(undefined, { maximumFractionDigits: 4 }).format(
        value
      )}
    </span>
  )
}

function EvaluationResults({ result }: { result: JsonRecord | null }) {
  if (!result) return null
  const partitions = asRecord(result.partitions)
  if (!partitions) return null

  const names = ["train", "validation", "test"].filter((name) =>
    asRecord(partitions[name])
  )
  const metricsByPartition = Object.fromEntries(
    names.map((name) => {
      const partition = asRecord(partitions[name])
      return [name, asRecord(partition?.metrics) ?? {}]
    })
  ) as Record<string, JsonRecord>
  const metricNames = [
    ...new Set(names.flatMap((name) => Object.keys(metricsByPartition[name]))),
  ]
  const testPartition = asRecord(partitions.test)
  const testCurves = asRecord(testPartition?.curves)
  const confusionMatrix = Array.isArray(testPartition?.confusion_matrix)
    ? testPartition.confusion_matrix.filter(
        (row): row is number[] =>
          Array.isArray(row) && row.every((value) => typeof value === "number")
      )
    : []
  const classLabels = Array.isArray(testPartition?.class_labels)
    ? testPartition.class_labels.filter(
        (item): item is string => typeof item === "string"
      )
    : []
  const roc = asPoints(testCurves?.roc)
  const precisionRecall = asPoints(testCurves?.precision_recall)
  const actualPredicted = asPoints(testCurves?.actual_vs_predicted)
  const residuals = asPoints(testCurves?.residuals_vs_predicted)
  const splitRows = asRecord(result.split_rows)

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Evaluation metrics</CardTitle>
          <CardDescription>
            Values are calculated from actual model predictions for each
            partition.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {splitRows && (
            <div className="grid gap-3 sm:grid-cols-3">
              {names.map((name) => (
                <div key={name} className="rounded-lg bg-muted/40 p-3">
                  <p className="text-xs text-muted-foreground capitalize">
                    {name} rows
                  </p>
                  <p className="mt-1 text-lg font-semibold tabular-nums">
                    {formatCount(asNumber(splitRows[name]) ?? 0)}
                  </p>
                </div>
              ))}
            </div>
          )}
          {metricNames.length > 0 ? (
            <div className="overflow-x-auto rounded-lg border">
              <table className="w-full min-w-[28rem] text-left text-sm">
                <thead className="bg-muted/60 text-xs text-muted-foreground">
                  <tr>
                    <th className="px-3 py-2 font-medium">Metric</th>
                    {names.map((name) => (
                      <th
                        key={name}
                        className="px-3 py-2 font-medium capitalize"
                      >
                        {name}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {metricNames.map((metric) => (
                    <tr key={metric}>
                      <th className="px-3 py-2 font-medium">
                        {metric.replaceAll("_", " ").toUpperCase()}
                      </th>
                      {names.map((name) => {
                        const value = asNumber(metricsByPartition[name][metric])
                        return (
                          <td key={name} className="px-3 py-2 tabular-nums">
                            {value === null ? (
                              "—"
                            ) : (
                              <MetricValue value={value} />
                            )}
                          </td>
                        )
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">
              No numeric metrics were returned.
            </p>
          )}
        </CardContent>
      </Card>

      {confusionMatrix.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Test confusion matrix</CardTitle>
            <CardDescription>
              Rows are actual classes and columns are predicted classes.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto rounded-lg border">
              <table className="w-full text-center text-sm">
                <thead className="bg-muted/60">
                  <tr>
                    <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">
                      Actual / predicted
                    </th>
                    {confusionMatrix[0].map((_, index) => (
                      <th key={index} className="px-3 py-2 text-xs font-medium">
                        {classLabels[index] ?? `Class ${index + 1}`}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {confusionMatrix.map((row, rowIndex) => (
                    <tr key={rowIndex}>
                      <th className="px-3 py-2 text-left text-xs font-medium">
                        {classLabels[rowIndex] ?? `Class ${rowIndex + 1}`}
                      </th>
                      {row.map((value, columnIndex) => (
                        <td
                          key={columnIndex}
                          className="px-3 py-2 font-semibold tabular-nums"
                        >
                          {formatCount(value)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {(roc.length > 0 ||
        precisionRecall.length > 0 ||
        actualPredicted.length > 0 ||
        residuals.length > 0) && (
        <Suspense
          fallback={
            <Card>
              <CardContent className="py-6 text-sm text-muted-foreground">
                Loading evaluation curves…
              </CardContent>
            </Card>
          }
        >
          <TrainingResultCharts
            roc={roc}
            precisionRecall={precisionRecall}
            actualPredicted={actualPredicted}
            residuals={residuals}
          />
        </Suspense>
      )}
    </div>
  )
}

function JobLogList({ items }: { items: TrainingJobLog[] }) {
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between gap-3">
          <div className="space-y-1">
            <CardTitle>Training activity</CardTitle>
            <CardDescription>
              Incremental worker messages, ordered by server cursor.
            </CardDescription>
          </div>
          <Badge variant="outline">{items.length} entries</Badge>
        </div>
      </CardHeader>
      <CardContent>
        {items.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Waiting for the worker to report activity…
          </p>
        ) : (
          <ol className="space-y-3">
            {items.map((item) => (
              <li key={item.id} className="flex gap-3 text-sm">
                <span className="mt-1 size-2 shrink-0 rounded-full bg-primary/70" />
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="outline" className="capitalize">
                      {item.stage}
                    </Badge>
                    <time className="text-xs text-muted-foreground">
                      {formatDate(item.created_at)}
                    </time>
                  </div>
                  <p className="leading-6">{item.message}</p>
                </div>
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  )
}

export function TrainingJobPage() {
  const { jobId = "" } = useParams()
  const location = useLocation()
  const experimentDraft = (
    location.state as ExperimentWizardLocationState | null
  )?.experimentDraft
  const queryClient = useQueryClient()
  const jobQuery = useQuery({
    queryKey: ["training-jobs", jobId],
    queryFn: () => getTrainingJob(jobId),
    enabled: Boolean(jobId),
    refetchInterval: (query) =>
      query.state.data &&
      (query.state.data.status === "queued" ||
        query.state.data.status === "running")
        ? 1_500
        : false,
    refetchIntervalInBackground: true,
  })
  const jobActive =
    jobQuery.data?.status === "queued" || jobQuery.data?.status === "running"
  const logsQuery = useQuery({
    queryKey: ["training-jobs", jobId, "logs"],
    queryFn: () => getTrainingJobLogs(jobId, 0, 250),
    enabled: Boolean(jobId) && Boolean(jobQuery.data),
    refetchInterval: jobActive ? 1_500 : false,
    refetchIntervalInBackground: true,
  })

  const cancelMutation = useMutation({
    mutationFn: () => cancelTrainingJob(jobId),
    onSuccess: (job) => {
      queryClient.setQueryData(["training-jobs", jobId], job)
      void queryClient.invalidateQueries({ queryKey: ["training-jobs"] })
    },
  })

  const job = jobQuery.data
  const isTerminal =
    job?.status === "succeeded" ||
    job?.status === "failed" ||
    job?.status === "cancelled"

  useEffect(() => {
    if (isTerminal) {
      void queryClient.invalidateQueries({
        queryKey: ["training-jobs", "list"],
      })
    }
  }, [isTerminal, queryClient])

  const result = asRecord(job?.result)
  const setupReviewState: ExperimentWizardLocationState | null = experimentDraft
    ? { experimentDraft }
    : job?.experiment_setup
      ? { experimentSetup: job.experiment_setup }
      : null

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <section className="space-y-3">
        <Link
          to="/experiments"
          className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="size-4" aria-hidden="true" /> Back to
          Experiments
        </Link>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <p className="text-sm font-medium text-primary">Model workspace</p>
            <h2 className="text-3xl font-semibold tracking-tight">
              Training run
            </h2>
            <p className="text-sm text-muted-foreground">
              {job
                ? `${algorithmLabel(job.algorithm_id)} · ${job.task_type}`
                : "Monitor your submitted training job."}
            </p>
          </div>
          {job && (
            <div className="flex flex-wrap items-center gap-2">
              <Badge
                variant={statusVariant(job.status)}
                className="gap-1.5 px-3 py-1.5 capitalize"
              >
                {statusIcon(job.status)} {job.status}
              </Badge>
              {(job.status === "queued" || job.status === "running") && (
                <Button
                  type="button"
                  variant="outline"
                  disabled={cancelMutation.isPending || job.cancel_requested}
                  onClick={() => cancelMutation.mutate()}
                >
                  {cancelMutation.isPending
                    ? "Requesting…"
                    : job.cancel_requested
                      ? "Cancellation requested"
                      : "Cancel run"}
                </Button>
              )}
            </div>
          )}
        </div>
      </section>

      {jobQuery.isPending ? (
        <Card>
          <CardContent className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
            <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />{" "}
            Loading training run…
          </CardContent>
        </Card>
      ) : jobQuery.isError ? (
        <Card>
          <CardContent className="space-y-3 py-7">
            <p role="alert" className="text-sm text-destructive">
              {trainingErrorMessage(jobQuery.error)}
            </p>
            <Button
              type="button"
              variant="outline"
              onClick={() => void jobQuery.refetch()}
            >
              <RefreshCw aria-hidden="true" /> Retry
            </Button>
          </CardContent>
        </Card>
      ) : job ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <SummaryCard
              label="Worker stage"
              value={job.stage}
              detail={
                job.cancel_requested
                  ? "Cancellation requested"
                  : "Current lifecycle stage"
              }
              icon={<Cpu className="size-4" aria-hidden="true" />}
            />
            <SummaryCard
              label="Elapsed time"
              value={formatDuration(job.elapsed_seconds)}
              detail={`Attempt ${job.attempt_count}`}
              icon={<Clock3 className="size-4" aria-hidden="true" />}
            />
            <SummaryCard
              label="Training rows"
              value={formatCount(job.train_rows)}
              detail={`${formatCount(job.generated_feature_count)} generated features`}
              icon={<ShieldCheck className="size-4" aria-hidden="true" />}
            />
            <SummaryCard
              label="Memory estimate"
              value={formatBytes(job.memory_estimate_bytes)}
              detail={`Budget ${formatBytes(job.memory_budget_bytes)}`}
              icon={<Cpu className="size-4" aria-hidden="true" />}
            />
          </div>

          {job.cancel_requested && job.status === "running" && (
            <div
              role="status"
              className="rounded-lg border border-dashed bg-muted/30 p-3 text-sm text-muted-foreground"
            >
              The worker will stop at its next safe checkpoint. An estimator fit
              already in progress is not forcibly interrupted.
            </div>
          )}
          {cancelMutation.error && (
            <div
              role="alert"
              className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive"
            >
              {trainingErrorMessage(cancelMutation.error)}
            </div>
          )}

          <JobLogList items={logsQuery.data?.items ?? []} />

          {job.status === "succeeded" && (
            <div className="flex items-start gap-2 rounded-lg border border-dashed bg-muted/30 p-3 text-sm">
              <CheckCircle2
                className="mt-0.5 size-4 shrink-0"
                aria-hidden="true"
              />
              Training, evaluation and artifact verification completed
              successfully.
            </div>
          )}
          {job.status === "failed" && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive"
            >
              <CircleAlert
                className="mt-0.5 size-4 shrink-0"
                aria-hidden="true"
              />
              Training did not complete.{" "}
              {job.error_code
                ? `Error code: ${job.error_code}.`
                : "Review the worker activity for details."}
            </div>
          )}
          {job.status === "cancelled" && (
            <div className="flex items-start gap-2 rounded-lg border border-dashed bg-muted/30 p-3 text-sm text-muted-foreground">
              <XCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              This training run was cancelled. No verified model artifact was
              published.
            </div>
          )}

          {isTerminal && result && <EvaluationResults result={result} />}

          {isTerminal && (
            <Card>
              <CardHeader>
                <CardTitle>Artifact lifecycle</CardTitle>
                <CardDescription>
                  The verified model artifact remains in private workspace
                  storage and is included in the source dataset’s deletion
                  review.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-medium">
                    {job.artifact_available
                      ? "Verified artifact saved"
                      : "No artifact available"}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {job.artifact_size_bytes
                      ? formatBytes(job.artifact_size_bytes)
                      : "An artifact is published only after verification succeeds."}
                  </p>
                </div>
                <Badge
                  variant={job.artifact_available ? "secondary" : "outline"}
                >
                  {job.artifact_available ? "Private storage" : "Not published"}
                </Badge>
              </CardContent>
            </Card>
          )}

          <div className="flex flex-wrap justify-between gap-3 border-t pt-4">
            <Button asChild variant="outline">
              <Link to="/experiments">
                <ArrowLeft aria-hidden="true" /> Back to Experiments
              </Link>
            </Button>
            {job.status === "succeeded" &&
              job.artifact_available &&
              setupReviewState && (
                <Button asChild variant="outline">
                  <Link to="/experiments/new" state={setupReviewState}>
                    Review experiment setup
                  </Link>
                </Button>
              )}
            <Button asChild variant="outline">
              <Link to="/experiments/new">Start another experiment</Link>
            </Button>
          </div>
        </>
      ) : null}
    </div>
  )
}

function SummaryCard({
  label,
  value,
  detail,
  icon,
}: {
  label: string
  value: string
  detail: string
  icon: ReactNode
}) {
  return (
    <Card>
      <CardContent className="space-y-2 p-4">
        <div className="flex items-center justify-between gap-3 text-muted-foreground">
          <p className="text-xs">{label}</p>
          {icon}
        </div>
        <p className="text-xl font-semibold capitalize tabular-nums">{value}</p>
        <p className="text-xs text-muted-foreground">{detail}</p>
      </CardContent>
    </Card>
  )
}
