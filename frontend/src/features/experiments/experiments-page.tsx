import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  ArrowRight,
  Boxes,
  Clock3,
  FlaskConical,
  GitCompare,
  Plus,
  RefreshCw,
  Trash2,
} from "lucide-react"
import { Link, useNavigate } from "react-router"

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
  listTrainingJobs,
  type TrainingJobList,
} from "@/features/training/training-api"
import {
  deleteExperiment,
  getExperimentDeletionImpact,
  ResourceDeletionError,
  resourceDeletionErrorMessage,
} from "@/features/deletion/deletion-api"
import { ResourceDeletionDialog } from "@/features/deletion/resource-deletion-dialog"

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

function statusVariant(status: TrainingJobList["items"][number]["status"]) {
  if (status === "succeeded") return "default" as const
  if (status === "failed") return "destructive" as const
  if (status === "cancelled") return "outline" as const
  return "secondary" as const
}

export function ExperimentsPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [selectedJobIds, setSelectedJobIds] = useState<string[]>([])
  const [deletingJobId, setDeletingJobId] = useState<string | null>(null)
  const [deletionError, setDeletionError] = useState<string | null>(null)
  const jobsQuery = useQuery({
    queryKey: ["training-jobs", "list"],
    queryFn: () => listTrainingJobs(25, 0),
    refetchInterval: (query) =>
      query.state.data?.items.some(
        (job) => job.status === "queued" || job.status === "running"
      )
        ? 3_000
        : false,
  })
  const jobs = jobsQuery.data?.items ?? []
  const deletionImpactQuery = useQuery({
    queryKey: ["experiments", deletingJobId, "deletion-impact"],
    queryFn: () => getExperimentDeletionImpact(deletingJobId!),
    enabled: Boolean(deletingJobId),
    staleTime: 0,
    refetchOnWindowFocus: false,
  })
  const compareMutation = useMutation({
    mutationFn: compareTrainingJobs,
    onSuccess: (comparison, jobIds) => {
      queryClient.setQueryData(
        ["training-jobs", "comparison", jobIds],
        comparison
      )
      const query = new URLSearchParams({ runs: jobIds.join(",") })
      navigate(`/experiments/compare?${query.toString()}`)
    },
  })
  const deletionMutation = useMutation({
    mutationFn: ({ jobId, token }: { jobId: string; token: string }) =>
      deleteExperiment(jobId, token),
    onSuccess: async (_result, variables) => {
      setSelectedJobIds((current) =>
        current.filter((id) => id !== variables.jobId)
      )
      setDeletingJobId(null)
      setDeletionError(null)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["training-jobs"] }),
        queryClient.invalidateQueries({ queryKey: ["models"] }),
        queryClient.invalidateQueries({ queryKey: ["datasets", "limits"] }),
      ])
    },
    onError: (error) => {
      if (
        error instanceof ResourceDeletionError &&
        error.impact &&
        deletingJobId
      ) {
        queryClient.setQueryData(
          ["experiments", deletingJobId, "deletion-impact"],
          error.impact
        )
      }
      setDeletionError(resourceDeletionErrorMessage(error))
    },
  })

  function toggleSelectedJob(jobId: string, checked: boolean) {
    setSelectedJobIds((current) => {
      if (checked) {
        if (current.length >= 4 || current.includes(jobId)) return current
        return [...current, jobId]
      }
      return current.filter((selectedId) => selectedId !== jobId)
    })
    compareMutation.reset()
  }

  async function confirmExperimentDeletion() {
    const jobId = deletingJobId
    const token = deletionImpactQuery.data?.impact_token
    if (!jobId || !token || deletionImpactQuery.data?.blockers.length) return
    setDeletionError(null)
    try {
      await deletionMutation.mutateAsync({ jobId, token })
    } catch {
      // The mutation handler refreshes stale impact and presents the safe error.
    }
  }

  return (
    <div className="space-y-7">
      <section className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <p className="text-sm font-medium text-primary">Model workspace</p>
          <h2 className="text-3xl font-semibold tracking-tight">Experiments</h2>
          <p className="max-w-2xl text-sm leading-6 text-muted-foreground">
            Prepare a dataset, configure a prediction task, train an estimator
            and review its evaluation results.
          </p>
        </div>
        <Button asChild>
          <Link to="/experiments/new">
            <Plus aria-hidden="true" /> Create New Experiment
          </Link>
        </Button>
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold">Training runs</h3>
            <p className="text-sm text-muted-foreground">
              Your recent runs, including active jobs and completed evaluations.
            </p>
          </div>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => void jobsQuery.refetch()}
            disabled={jobsQuery.isFetching}
          >
            <RefreshCw
              className={jobsQuery.isFetching ? "animate-spin" : ""}
              aria-hidden="true"
            />
            Refresh
          </Button>
        </div>

        <div className="flex flex-col gap-3 rounded-xl border bg-card p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1">
            <p className="text-sm font-medium">Compare completed runs</p>
            <p className="text-xs text-muted-foreground">
              Select 2–4 successful runs. They must share the same dataset
              version, target and evaluation split.
            </p>
            <p
              className="text-xs text-muted-foreground tabular-nums"
              aria-live="polite"
            >
              {selectedJobIds.length} of 4 selected
            </p>
          </div>
          <Button
            type="button"
            onClick={() => compareMutation.mutate(selectedJobIds)}
            disabled={selectedJobIds.length < 2 || compareMutation.isPending}
            className="shrink-0"
          >
            <GitCompare aria-hidden="true" />
            {compareMutation.isPending
              ? "Preparing comparison…"
              : "Compare selected"}
          </Button>
          {compareMutation.isError && (
            <p role="alert" className="basis-full text-sm text-destructive">
              {comparisonErrorMessage(compareMutation.error)}
            </p>
          )}
        </div>

        {jobsQuery.isPending ? (
          <Card>
            <CardContent className="py-8 text-sm text-muted-foreground">
              Loading your training runs…
            </CardContent>
          </Card>
        ) : jobsQuery.isError ? (
          <Card>
            <CardContent className="space-y-3 py-7">
              <p role="alert" className="text-sm text-destructive">
                Your training runs could not be loaded. Check your connection
                and retry.
              </p>
              <Button
                type="button"
                variant="outline"
                onClick={() => void jobsQuery.refetch()}
              >
                Retry
              </Button>
            </CardContent>
          </Card>
        ) : jobs.length === 0 ? (
          <Card>
            <CardHeader>
              <div className="flex items-center gap-3">
                <div className="grid size-10 place-items-center rounded-xl bg-muted text-muted-foreground">
                  <FlaskConical className="size-5" aria-hidden="true" />
                </div>
                <div className="space-y-1">
                  <CardTitle>No training runs yet</CardTitle>
                  <CardDescription>
                    Your submitted runs will appear here. Start with a ready
                    dataset version.
                  </CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              <Button asChild variant="outline">
                <Link to="/experiments/new">
                  Set up your first experiment <ArrowRight aria-hidden="true" />
                </Link>
              </Button>
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-3">
            {jobs.map((job) => (
              <div
                key={job.id}
                className="flex flex-col gap-3 rounded-xl border bg-card p-4 transition-colors hover:bg-muted/20 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="flex min-w-0 items-start gap-3">
                  <label className="flex shrink-0 items-center gap-2 pt-2 text-xs text-muted-foreground">
                    <input
                      type="checkbox"
                      checked={selectedJobIds.includes(job.id)}
                      disabled={
                        job.status !== "succeeded" ||
                        (!selectedJobIds.includes(job.id) &&
                          selectedJobIds.length >= 4)
                      }
                      onChange={(event) =>
                        toggleSelectedJob(job.id, event.currentTarget.checked)
                      }
                      aria-label={`Select ${algorithmLabel(job.algorithm_id)} run created ${formatDate(job.created_at)} for comparison`}
                      className="size-4 rounded border-input accent-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:cursor-not-allowed"
                    />
                  </label>
                  <div className="flex min-w-0 items-start gap-3">
                    <div className="mt-0.5 grid size-9 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
                      <FlaskConical className="size-4" aria-hidden="true" />
                    </div>
                    <div className="min-w-0 space-y-1">
                      <Link
                        to={`/training-jobs/${job.id}`}
                        className="group inline-flex max-w-full items-center gap-2 rounded-sm text-sm font-semibold hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                      >
                        <span className="truncate">
                          {algorithmLabel(job.algorithm_id)}
                        </span>
                        <ArrowRight
                          className="size-3.5 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5"
                          aria-hidden="true"
                        />
                      </Link>
                      <p className="text-xs text-muted-foreground capitalize">
                        {job.task_type} · {job.matrix_format} matrix ·{" "}
                        {formatDate(job.created_at)}
                      </p>
                      <div className="flex flex-wrap items-center gap-2">
                        {job.artifact_available && (
                          <Badge variant="outline">Artifact saved</Badge>
                        )}
                        {job.artifact_size_bytes !== null && (
                          <span className="text-xs text-muted-foreground">
                            {(job.artifact_size_bytes / 1024).toFixed(1)} KB
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2 pl-7 sm:shrink-0 sm:pl-0">
                  {job.status === "succeeded" && job.artifact_available && (
                    <Button asChild type="button" size="sm" variant="outline">
                      <Link
                        to={`/models?registerRun=${encodeURIComponent(job.id)}`}
                      >
                        <Boxes aria-hidden="true" /> Register model
                      </Link>
                    </Button>
                  )}
                  <Button
                    type="button"
                    size="icon-sm"
                    variant="ghost"
                    aria-label={`Review deletion of ${algorithmLabel(job.algorithm_id)} experiment`}
                    onClick={() => {
                      deletionMutation.reset()
                      setDeletionError(null)
                      setDeletingJobId(job.id)
                    }}
                  >
                    <Trash2 aria-hidden="true" />
                  </Button>
                  <Badge
                    variant={statusVariant(job.status)}
                    className="capitalize"
                  >
                    {job.status}
                  </Badge>
                  <Clock3
                    className="size-4 text-muted-foreground"
                    aria-hidden="true"
                  />
                </div>
              </div>
            ))}
            {jobsQuery.data && jobsQuery.data.total > jobs.length && (
              <p className="text-center text-xs text-muted-foreground">
                Showing the 25 most recent runs.
              </p>
            )}
          </div>
        )}
      </section>
      <ResourceDeletionDialog
        key={
          deletionImpactQuery.data?.impact_token ?? deletingJobId ?? "closed"
        }
        open={Boolean(deletingJobId)}
        title="Review experiment deletion"
        description="This permanently deletes the selected experiment run, its saved artifacts, and every registered model version created from it. Any affected model entry remains, even if it becomes empty."
        impact={deletionImpactQuery.data}
        isLoading={deletionImpactQuery.isPending}
        isFetching={deletionImpactQuery.isFetching}
        isDeleting={deletionMutation.isPending}
        loadError={
          deletionImpactQuery.isError
            ? resourceDeletionErrorMessage(deletionImpactQuery.error)
            : undefined
        }
        deletionError={deletionError ?? undefined}
        onClose={() => {
          setDeletingJobId(null)
          setDeletionError(null)
        }}
        onRefresh={() => {
          setDeletionError(null)
          void deletionImpactQuery.refetch()
        }}
        onConfirm={() => void confirmExperimentDeletion()}
      />
    </div>
  )
}
