import { useQuery } from "@tanstack/react-query"
import { ArrowRight, Plus, RefreshCw } from "lucide-react"
import { Link } from "react-router"

import { Button } from "@/components/ui/button"
import { formatDate, listDatasets } from "@/features/datasets/datasets-api"
import {
  listTrainingJobs,
  type TrainingJobList,
} from "@/features/training/training-api"

const DATASET_PAGE_SIZE = 25
const TRAINING_JOB_PAGE_SIZE = 25
const RECENT_ACTIVITY_LIMIT = 5

function algorithmLabel(value: string) {
  return value
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ")
}

function statusTone(status: TrainingJobList["items"][number]["status"]) {
  if (status === "succeeded") return "bg-emerald-500"
  if (status === "failed") return "bg-destructive"
  if (status === "cancelled") return "bg-muted-foreground"
  if (status === "running") return "bg-sky-500"
  return "bg-amber-500"
}

function statusLabel(status: TrainingJobList["items"][number]["status"]) {
  return status.charAt(0).toUpperCase() + status.slice(1)
}

export function DashboardPage() {
  const datasetsQuery = useQuery({
    queryKey: ["datasets", "list", 0],
    queryFn: () => listDatasets(DATASET_PAGE_SIZE, 0),
  })
  const experimentsQuery = useQuery({
    queryKey: ["training-jobs", "list"],
    queryFn: () => listTrainingJobs(TRAINING_JOB_PAGE_SIZE, 0),
    refetchInterval: (query) =>
      query.state.data?.items.some(
        (job) => job.status === "queued" || job.status === "running"
      )
        ? 3_000
        : false,
  })

  const recentJobs =
    experimentsQuery.data?.items.slice(0, RECENT_ACTIVITY_LIMIT) ?? []
  const hasDatasets = (datasetsQuery.data?.total ?? 0) > 0
  const emptyActivityAction = datasetsQuery.isPending
    ? null
    : {
        to: datasetsQuery.isError
          ? "/datasets"
          : hasDatasets
            ? "/experiments/new"
            : "/datasets",
        label: datasetsQuery.isError
          ? "Open datasets"
          : hasDatasets
            ? "Create an experiment"
            : "Upload a dataset",
      }

  return (
    <div className="mx-auto w-full max-w-6xl space-y-12">
      <section className="space-y-3">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div className="space-y-2">
            <p className="text-xs font-medium tracking-[0.12em] text-primary uppercase">
              Workspace overview
            </p>
            <h2 className="text-3xl font-semibold tracking-tight sm:text-4xl">
              Build something intelligent.
            </h2>
            <p className="max-w-xl text-sm leading-6 text-muted-foreground">
              Your datasets, experiments and models, all in one place.
            </p>
          </div>
          <Button asChild className="shrink-0">
            <Link to="/experiments/new">
              <Plus aria-hidden="true" /> New experiment
            </Link>
          </Button>
        </div>
      </section>

      <section aria-labelledby="recent-activity-heading" className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3 border-b pb-3">
          <div className="space-y-1">
            <h3
              id="recent-activity-heading"
              className="text-lg font-semibold tracking-tight"
            >
              Recent activity
            </h3>
            <p className="text-sm text-muted-foreground">
              The latest experiment runs in your workspace.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <Button
              type="button"
              size="icon-sm"
              variant="ghost"
              aria-label="Refresh recent activity"
              onClick={() => void experimentsQuery.refetch()}
              disabled={experimentsQuery.isFetching}
            >
              <RefreshCw
                className={experimentsQuery.isFetching ? "animate-spin" : ""}
                aria-hidden="true"
              />
            </Button>
            <Link
              to="/experiments"
              className="inline-flex items-center gap-1 text-sm text-muted-foreground transition-colors hover:text-foreground"
            >
              All experiments{" "}
              <ArrowRight className="size-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>

        {experimentsQuery.isPending ? (
          <p className="py-6 text-sm text-muted-foreground" role="status">
            Loading recent activity…
          </p>
        ) : experimentsQuery.isError ? (
          <div className="flex flex-wrap items-center gap-3 py-6">
            <p className="text-sm text-destructive" role="alert">
              Recent activity could not be loaded.
            </p>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => void experimentsQuery.refetch()}
              disabled={experimentsQuery.isFetching}
            >
              Retry
            </Button>
          </div>
        ) : recentJobs.length === 0 ? (
          <div className="py-8">
            <p className="text-base font-medium">No experiment activity yet</p>
            <p className="mt-1 max-w-xl text-sm leading-6 text-muted-foreground">
              {datasetsQuery.isPending
                ? "Checking your datasets so we can suggest the next step."
                : datasetsQuery.isError
                  ? "Your dataset count could not be checked. Open the dataset library to continue."
                  : hasDatasets
                    ? "Your datasets are ready. Create an experiment to see its training progress and results here."
                    : "Upload a dataset to begin preparing experiments and training models."}
            </p>
            {emptyActivityAction && (
              <Link
                to={emptyActivityAction.to}
                className="mt-4 inline-flex items-center gap-1 text-sm font-medium text-foreground underline decoration-border underline-offset-4 transition-colors hover:decoration-foreground"
              >
                {emptyActivityAction.label}
                <ArrowRight className="size-3.5" aria-hidden="true" />
              </Link>
            )}
          </div>
        ) : (
          <ul className="divide-y divide-border/70">
            {recentJobs.map((job) => (
              <li key={job.id}>
                <Link
                  to={`/training-jobs/${job.id}`}
                  className="group flex flex-col gap-2 py-4 transition-colors outline-none hover:bg-muted/20 focus-visible:bg-muted/20 sm:flex-row sm:items-center sm:justify-between sm:px-2"
                >
                  <div className="min-w-0 space-y-1">
                    <p className="truncate text-sm font-medium transition-colors group-hover:text-primary">
                      {algorithmLabel(job.algorithm_id)}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {job.task_type === "classification"
                        ? "Classification"
                        : "Regression"}
                      {" · "}
                      <time dateTime={job.created_at}>
                        {formatDate(job.created_at)}
                      </time>
                    </p>
                  </div>
                  <span className="inline-flex items-center gap-2 text-xs text-muted-foreground">
                    <span
                      className={`size-1.5 rounded-full ${statusTone(job.status)}`}
                      aria-hidden="true"
                    />
                    {statusLabel(job.status)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}

        {experimentsQuery.data &&
          experimentsQuery.data.total > recentJobs.length && (
            <p className="pt-1 text-xs text-muted-foreground">
              Showing the {recentJobs.length} most recent runs.
            </p>
          )}
      </section>
    </div>
  )
}
