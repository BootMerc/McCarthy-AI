import { useQuery } from "@tanstack/react-query"
import { ArrowRight, Clock3, FlaskConical, Plus, RefreshCw } from "lucide-react"
import { Link } from "react-router"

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
  listTrainingJobs,
  type TrainingJobList,
} from "@/features/training/training-api"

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
              <Link
                key={job.id}
                to={`/training-jobs/${job.id}`}
                className="group flex flex-col gap-3 rounded-xl border bg-card p-4 transition-colors hover:bg-muted/30 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="flex min-w-0 items-start gap-3">
                  <div className="mt-0.5 grid size-9 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
                    <FlaskConical className="size-4" aria-hidden="true" />
                  </div>
                  <div className="min-w-0 space-y-1">
                    <p className="truncate text-sm font-semibold">
                      {algorithmLabel(job.algorithm_id)}
                    </p>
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
                <div className="flex items-center gap-3 sm:shrink-0">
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
                  <ArrowRight
                    className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </div>
              </Link>
            ))}
            {jobsQuery.data && jobsQuery.data.total > jobs.length && (
              <p className="text-center text-xs text-muted-foreground">
                Showing the 25 most recent runs.
              </p>
            )}
          </div>
        )}
      </section>
    </div>
  )
}
