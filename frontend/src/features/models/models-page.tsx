import { useState } from "react"
import {
  ArrowLeft,
  ArrowRight,
  Boxes,
  CalendarClock,
  Download,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate, useParams, useSearchParams } from "react-router"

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
  appendModelVersion,
  createModel,
  downloadModelBundle,
  getModel,
  listModelVersions,
  listModels,
  listRegisterableTrainingRuns,
  modelErrorMessage,
  updateModel,
  type ModelSummary,
  type ModelVersion,
  type TrainingJobList,
} from "@/features/models/models-api"
import {
  deleteModel,
  deleteModelVersion,
  getModelDeletionImpact,
  getModelVersionDeletionImpact,
  ResourceDeletionError,
  resourceDeletionErrorMessage,
  type ResourceDeletionImpact,
} from "@/features/deletion/deletion-api"
import { ResourceDeletionDialog } from "@/features/deletion/resource-deletion-dialog"

type DeletionTarget = { kind: "model" } | { kind: "version"; versionId: string }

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

function isRegisterable(job: TrainingJobList["items"][number]) {
  return job.status === "succeeded" && job.artifact_available
}

function formatRunLabel(job: TrainingJobList["items"][number]) {
  return `${algorithmLabel(job.algorithm_id)} · ${job.task_type} · ${formatDate(job.created_at)}`
}

function RegistrationDialog({
  open,
  initialRunId,
  onClose,
}: {
  open: boolean
  initialRunId: string
  onClose: () => void
}) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [name, setName] = useState("")
  const [description, setDescription] = useState("")
  const [sourceRunId, setSourceRunId] = useState(initialRunId)
  const runsQuery = useQuery({
    queryKey: ["training-jobs", "registerable"],
    queryFn: listRegisterableTrainingRuns,
    enabled: open,
  })
  const eligibleRuns = (runsQuery.data?.items ?? []).filter(isRegisterable)
  const selectedSourceRunId = sourceRunId || eligibleRuns[0]?.id || ""
  const selectedRun = eligibleRuns.find((run) => run.id === selectedSourceRunId)
  const createMutation = useMutation({
    mutationFn: () =>
      createModel({
        name: name.trim(),
        description: description.trim() || null,
        source_training_job_id: selectedSourceRunId,
      }),
    onSuccess: async ({ model }) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["models", "list"] }),
        queryClient.invalidateQueries({ queryKey: ["training-jobs"] }),
      ])
      onClose()
      navigate(`/models/${model.id}`)
    },
  })

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center bg-black/55 p-4 backdrop-blur-[2px]"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !createMutation.isPending)
          onClose()
      }}
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="model-register-title"
        className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-xl border bg-background p-5 shadow-2xl sm:p-6"
      >
        <div className="flex items-start gap-3">
          <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary">
            <Boxes className="size-5" aria-hidden="true" />
          </div>
          <div className="min-w-0 flex-1">
            <h2 id="model-register-title" className="text-lg font-semibold">
              Register a model
            </h2>
            <p className="mt-1 text-sm leading-6 text-muted-foreground">
              Save a verified successful training run as the first immutable
              version of a reusable model.
            </p>
          </div>
          <Button
            type="button"
            size="icon-sm"
            variant="ghost"
            aria-label="Close model registration"
            disabled={createMutation.isPending}
            onClick={onClose}
          >
            ×
          </Button>
        </div>

        {runsQuery.isPending ? (
          <div className="flex min-h-32 items-center justify-center text-sm text-muted-foreground">
            Loading successful training runs…
          </div>
        ) : runsQuery.isError ? (
          <p
            role="alert"
            className="mt-5 rounded-lg border p-3 text-sm text-destructive"
          >
            {modelErrorMessage(runsQuery.error)}
          </p>
        ) : eligibleRuns.length === 0 ? (
          <div className="mt-5 space-y-3 rounded-lg border p-4">
            <p className="text-sm font-medium">No registerable runs yet</p>
            <p className="text-sm text-muted-foreground">
              Finish an experiment successfully and verify its model artifact
              before registering it.
            </p>
            <Button asChild variant="outline" size="sm">
              <Link to="/experiments">Go to experiments</Link>
            </Button>
          </div>
        ) : (
          <form
            className="mt-5 space-y-4"
            onSubmit={(event) => {
              event.preventDefault()
              createMutation.mutate()
            }}
          >
            <div className="space-y-1.5">
              <label htmlFor="model-name" className="text-sm font-medium">
                Model name
              </label>
              <input
                id="model-name"
                required
                maxLength={120}
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="Customer conversion model"
                className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
              />
            </div>
            <div className="space-y-1.5">
              <label
                htmlFor="model-description"
                className="text-sm font-medium"
              >
                Description{" "}
                <span className="font-normal text-muted-foreground">
                  (optional)
                </span>
              </label>
              <textarea
                id="model-description"
                rows={3}
                maxLength={2000}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="What this model is intended to predict."
                className="w-full resize-y rounded-lg border bg-background px-3 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="model-source-run" className="text-sm font-medium">
                Successful training run
              </label>
              <select
                id="model-source-run"
                required
                value={selectedSourceRunId}
                onChange={(event) => setSourceRunId(event.target.value)}
                className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
              >
                <option value="" disabled>
                  Choose a training run
                </option>
                {eligibleRuns.map((run) => (
                  <option key={run.id} value={run.id}>
                    {formatRunLabel(run)}
                  </option>
                ))}
              </select>
              {selectedRun && (
                <p className="text-xs text-muted-foreground">
                  Verified artifact ·{" "}
                  {formatBytes(selectedRun.artifact_size_bytes ?? 0)}
                </p>
              )}
            </div>
            {createMutation.isError && (
              <p
                role="alert"
                className="rounded-lg border border-destructive/25 bg-destructive/5 p-3 text-sm text-destructive"
              >
                {modelErrorMessage(createMutation.error)}
              </p>
            )}
            <div className="flex flex-col-reverse justify-end gap-2 border-t pt-4 sm:flex-row">
              <Button
                type="button"
                variant="outline"
                disabled={createMutation.isPending}
                onClick={onClose}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                disabled={
                  !name.trim() ||
                  !selectedSourceRunId ||
                  createMutation.isPending
                }
              >
                {createMutation.isPending ? "Registering…" : "Register model"}
              </Button>
            </div>
          </form>
        )}
      </section>
    </div>
  )
}

export function ModelsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const registerRunId = searchParams.get("registerRun") ?? ""
  const [manualRegistrationOpen, setManualRegistrationOpen] = useState(false)
  const registrationOpen = Boolean(registerRunId) || manualRegistrationOpen
  const modelsQuery = useQuery({
    queryKey: ["models", "list"],
    queryFn: () => listModels(50, 0),
  })

  function closeRegistration() {
    setManualRegistrationOpen(false)
    setSearchParams(
      (current) => {
        const next = new URLSearchParams(current)
        next.delete("registerRun")
        return next
      },
      { replace: true }
    )
  }

  return (
    <div className="space-y-7">
      <section className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <p className="text-sm font-medium text-primary">Model workspace</p>
          <h2 className="text-3xl font-semibold tracking-tight">Models</h2>
          <p className="max-w-2xl text-sm leading-6 text-muted-foreground">
            Keep verified models and their immutable versions in one place.
            Download a portable bundle whenever you need to use a model
            elsewhere.
          </p>
        </div>
        <Button type="button" onClick={() => setManualRegistrationOpen(true)}>
          <Plus aria-hidden="true" /> Register a model
        </Button>
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold">Your model registry</h3>
            <p className="text-sm text-muted-foreground">
              Each version preserves its source run, configuration and verified
              artifact.
            </p>
          </div>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => void modelsQuery.refetch()}
            disabled={modelsQuery.isFetching}
          >
            <RefreshCw
              className={modelsQuery.isFetching ? "animate-spin" : ""}
              aria-hidden="true"
            />
            Refresh
          </Button>
        </div>

        {modelsQuery.isPending ? (
          <Card>
            <CardContent className="py-9 text-sm text-muted-foreground">
              Loading your model registry…
            </CardContent>
          </Card>
        ) : modelsQuery.isError ? (
          <Card>
            <CardContent className="space-y-3 py-7">
              <p role="alert" className="text-sm text-destructive">
                {modelErrorMessage(modelsQuery.error)}
              </p>
              <Button
                type="button"
                variant="outline"
                onClick={() => void modelsQuery.refetch()}
              >
                Retry
              </Button>
            </CardContent>
          </Card>
        ) : modelsQuery.data.items.length === 0 ? (
          <Card>
            <CardHeader>
              <div className="flex items-center gap-3">
                <div className="grid size-10 place-items-center rounded-xl bg-muted text-muted-foreground">
                  <Boxes className="size-5" aria-hidden="true" />
                </div>
                <div className="space-y-1">
                  <CardTitle>No registered models yet</CardTitle>
                  <CardDescription>
                    A successful training run can become the first version of a
                    reusable model.
                  </CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              <Button
                type="button"
                onClick={() => setManualRegistrationOpen(true)}
              >
                Register from a training run <ArrowRight aria-hidden="true" />
              </Button>
              <Button asChild variant="outline">
                <Link to="/experiments">View experiments</Link>
              </Button>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {modelsQuery.data.items.map((model) => (
              <ModelCard key={model.id} model={model} />
            ))}
          </div>
        )}

        {modelsQuery.data &&
          modelsQuery.data.total > modelsQuery.data.items.length && (
            <p className="text-center text-xs text-muted-foreground">
              Showing the 50 most recently updated models.
            </p>
          )}
      </section>

      <div className="grid gap-3 rounded-xl border bg-muted/20 p-4 sm:grid-cols-2">
        <div className="flex items-start gap-2">
          <ShieldCheck
            className="mt-0.5 size-4 shrink-0 text-primary"
            aria-hidden="true"
          />
          <div>
            <p className="text-sm font-medium">Verified model files</p>
            <p className="mt-1 text-xs leading-5 text-muted-foreground">
              Bundles are rechecked before export and use the fixed safe-loading
              policy.
            </p>
          </div>
        </div>
        <div className="flex items-start gap-2">
          <Sparkles
            className="mt-0.5 size-4 shrink-0 text-primary"
            aria-hidden="true"
          />
          <div>
            <p className="text-sm font-medium">Immutable versions</p>
            <p className="mt-1 text-xs leading-5 text-muted-foreground">
              Registering an improved run adds a version without replacing
              earlier ones.
            </p>
          </div>
        </div>
      </div>

      <RegistrationDialog
        key={registerRunId}
        open={registrationOpen}
        initialRunId={registerRunId}
        onClose={closeRegistration}
      />
    </div>
  )
}

function ModelCard({ model }: { model: ModelSummary }) {
  return (
    <Card className="h-full">
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <div className="flex min-w-0 items-start gap-3">
            <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary">
              <Boxes className="size-5" aria-hidden="true" />
            </div>
            <div className="min-w-0 space-y-1">
              <CardTitle className="truncate">{model.name}</CardTitle>
              <CardDescription className="line-clamp-2 min-h-10">
                {model.description || "No description added."}
              </CardDescription>
            </div>
          </div>
          <Badge variant="secondary">
            {model.version_count}{" "}
            {model.version_count === 1 ? "version" : "versions"}
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="mt-auto space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
          <span>
            {model.latest_version_number === null
              ? "No versions yet"
              : `Latest · v${model.latest_version_number}`}
          </span>
          <span>Updated {formatDate(model.updated_at)}</span>
        </div>
        <Button asChild variant="outline" className="w-full">
          <Link to={`/models/${model.id}`}>
            Open model <ArrowRight aria-hidden="true" />
          </Link>
        </Button>
      </CardContent>
    </Card>
  )
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null
}

function versionTestMetrics(version: ModelVersion) {
  const snapshot = asRecord(version.evaluation_snapshot)
  const partitions = asRecord(snapshot?.partitions)
  const test = asRecord(partitions?.test)
  const metrics = asRecord(test?.metrics)
  return Object.entries(metrics ?? {}).filter(
    (entry): entry is [string, number] =>
      typeof entry[1] === "number" && Number.isFinite(entry[1])
  )
}

export function ModelDetailPage() {
  const { modelId = "" } = useParams()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [appendOpen, setAppendOpen] = useState(false)
  const [sourceRunId, setSourceRunId] = useState("")
  const [editing, setEditing] = useState(false)
  const [name, setName] = useState("")
  const [description, setDescription] = useState("")
  const [deletionTarget, setDeletionTarget] = useState<DeletionTarget | null>(
    null
  )
  const [deletionError, setDeletionError] = useState<string | null>(null)
  const modelQuery = useQuery({
    queryKey: ["models", "detail", modelId],
    queryFn: () => getModel(modelId),
    enabled: Boolean(modelId),
  })
  const versionsQuery = useQuery({
    queryKey: ["models", modelId, "versions"],
    queryFn: () => listModelVersions(modelId, 100, 0),
    enabled: Boolean(modelId),
  })
  const deletionQueryKey = [
    "models",
    modelId,
    "deletion-impact",
    deletionTarget?.kind ?? "none",
    deletionTarget?.kind === "version" ? deletionTarget.versionId : "model",
  ] as const
  const deletionImpactQuery = useQuery({
    queryKey: deletionQueryKey,
    queryFn: () =>
      deletionTarget?.kind === "version"
        ? getModelVersionDeletionImpact(modelId, deletionTarget.versionId)
        : getModelDeletionImpact(modelId),
    enabled: Boolean(modelId && deletionTarget),
    staleTime: 0,
    refetchOnWindowFocus: false,
  })
  const runsQuery = useQuery({
    queryKey: ["training-jobs", "registerable"],
    queryFn: listRegisterableTrainingRuns,
    enabled: appendOpen,
  })
  const registeredRunIds = new Set(
    (versionsQuery.data?.items ?? []).map(
      (version) => version.source_training_job_id
    )
  )
  const eligibleRuns = (runsQuery.data?.items ?? []).filter(
    (job) => isRegisterable(job) && !registeredRunIds.has(job.id)
  )
  const selectedSourceRunId = sourceRunId || eligibleRuns[0]?.id || ""

  const appendMutation = useMutation({
    mutationFn: () => appendModelVersion(modelId, selectedSourceRunId),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ["models", "detail", modelId],
        }),
        queryClient.invalidateQueries({
          queryKey: ["models", modelId, "versions"],
        }),
        queryClient.invalidateQueries({ queryKey: ["models", "list"] }),
        queryClient.invalidateQueries({ queryKey: ["training-jobs"] }),
      ])
      setAppendOpen(false)
      setSourceRunId("")
    },
  })
  const updateMutation = useMutation({
    mutationFn: () =>
      updateModel(modelId, {
        name: name.trim(),
        description: description.trim() || null,
      }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ["models", "detail", modelId],
        }),
        queryClient.invalidateQueries({ queryKey: ["models", "list"] }),
      ])
      setEditing(false)
    },
  })
  const downloadMutation = useMutation({
    mutationFn: (versionId: string) => downloadModelBundle(modelId, versionId),
    onSuccess: ({ blob, filename }) => {
      const objectUrl = URL.createObjectURL(blob)
      const anchor = document.createElement("a")
      anchor.href = objectUrl
      anchor.download = filename
      document.body.append(anchor)
      anchor.click()
      anchor.remove()
      URL.revokeObjectURL(objectUrl)
    },
  })
  const deletionMutation = useMutation({
    mutationFn: ({
      target,
      token,
    }: {
      target: DeletionTarget
      token: string
    }) =>
      target.kind === "version"
        ? deleteModelVersion(modelId, target.versionId, token)
        : deleteModel(modelId, token),
    onSuccess: async (_result, variables) => {
      setDeletionTarget(null)
      setDeletionError(null)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["models"] }),
        queryClient.invalidateQueries({ queryKey: ["training-jobs"] }),
        queryClient.invalidateQueries({ queryKey: ["datasets", "limits"] }),
      ])
      if (variables.target.kind === "model") navigate("/models")
    },
    onError: (error) => {
      if (error instanceof ResourceDeletionError && error.impact) {
        queryClient.setQueryData(deletionQueryKey, error.impact)
      }
      setDeletionError(resourceDeletionErrorMessage(error))
    },
  })

  async function confirmRegistryDeletion() {
    const target = deletionTarget
    const token = deletionImpactQuery.data?.impact_token
    if (!target || !token || deletionImpactQuery.data?.blockers.length) return
    setDeletionError(null)
    try {
      await deletionMutation.mutateAsync({ target, token })
    } catch {
      // The mutation handler refreshes stale impact and displays the safe error.
    }
  }

  if (modelQuery.isPending || versionsQuery.isPending) {
    return (
      <Card>
        <CardContent className="py-10 text-sm text-muted-foreground">
          Loading model details…
        </CardContent>
      </Card>
    )
  }

  if (
    modelQuery.isError ||
    !modelQuery.data ||
    versionsQuery.isError ||
    !versionsQuery.data
  ) {
    return (
      <Card>
        <CardContent className="space-y-3 py-8">
          <p role="alert" className="text-sm text-destructive">
            {modelErrorMessage(modelQuery.error ?? versionsQuery.error)}
          </p>
          <Button asChild variant="outline">
            <Link to="/models">Back to models</Link>
          </Button>
        </CardContent>
      </Card>
    )
  }

  const model = modelQuery.data
  const versions = versionsQuery.data.items

  return (
    <div className="space-y-7">
      <div>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => navigate("/models")}
        >
          <ArrowLeft aria-hidden="true" /> All models
        </Button>
      </div>

      <section className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex min-w-0 items-start gap-3">
          <div className="grid size-12 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary">
            <Boxes className="size-6" aria-hidden="true" />
          </div>
          <div className="min-w-0 space-y-1">
            <p className="text-sm font-medium text-primary">Model registry</p>
            <h2 className="text-3xl font-semibold tracking-tight break-words">
              {model.name}
            </h2>
            <p className="max-w-2xl text-sm leading-6 text-muted-foreground">
              {model.description || "No description added."}
            </p>
            <p className="text-xs text-muted-foreground">
              Created {formatDate(model.created_at)} · Updated{" "}
              {formatDate(model.updated_at)}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2 sm:shrink-0">
          <Button
            type="button"
            variant="outline"
            onClick={() => {
              if (!editing) {
                setName(model.name)
                setDescription(model.description ?? "")
              }
              setEditing((value) => !value)
            }}
          >
            {editing ? "Cancel edit" : "Edit model details"}
          </Button>
          <Button type="button" onClick={() => setAppendOpen(true)}>
            <Plus aria-hidden="true" /> Add version
          </Button>
          <Button
            type="button"
            variant="destructive"
            onClick={() => {
              deletionMutation.reset()
              setDeletionError(null)
              setDeletionTarget({ kind: "model" })
            }}
          >
            <Trash2 aria-hidden="true" /> Delete model
          </Button>
        </div>
      </section>

      {editing && (
        <Card>
          <CardHeader>
            <CardTitle>Edit model details</CardTitle>
            <CardDescription>
              Name and description can change. Registered version facts remain
              immutable.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-3 md:grid-cols-[1fr_2fr_auto] md:items-end"
              onSubmit={(event) => {
                event.preventDefault()
                updateMutation.mutate()
              }}
            >
              <div className="space-y-1.5">
                <label
                  htmlFor="edit-model-name"
                  className="text-sm font-medium"
                >
                  Model name
                </label>
                <input
                  id="edit-model-name"
                  required
                  maxLength={120}
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
                />
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="edit-model-description"
                  className="text-sm font-medium"
                >
                  Description
                </label>
                <input
                  id="edit-model-description"
                  maxLength={2000}
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                  className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
                />
              </div>
              <Button
                type="submit"
                disabled={!name.trim() || updateMutation.isPending}
              >
                {updateMutation.isPending ? "Saving…" : "Save changes"}
              </Button>
            </form>
            {updateMutation.isError && (
              <p role="alert" className="mt-3 text-sm text-destructive">
                {modelErrorMessage(updateMutation.error)}
              </p>
            )}
          </CardContent>
        </Card>
      )}

      <section className="space-y-3">
        <div className="flex items-end justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold">Version history</h3>
            <p className="text-sm text-muted-foreground">
              {versions.length} saved{" "}
              {versions.length === 1 ? "version" : "versions"}; each keeps its
              own verified artifact.
            </p>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void versionsQuery.refetch()}
            disabled={versionsQuery.isFetching}
          >
            <RefreshCw
              className={versionsQuery.isFetching ? "animate-spin" : ""}
              aria-hidden="true"
            />
            Refresh
          </Button>
        </div>

        {versions.length === 0 ? (
          <Card>
            <CardContent className="py-8 text-sm text-muted-foreground">
              This model has no versions. Register a successful training run to
              add its first version.
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-3">
            {versions.map((version) => (
              <VersionCard
                key={version.id}
                version={version}
                downloading={
                  downloadMutation.isPending &&
                  downloadMutation.variables === version.id
                }
                onDownload={() => downloadMutation.mutate(version.id)}
                onDelete={() => {
                  deletionMutation.reset()
                  setDeletionError(null)
                  setDeletionTarget({ kind: "version", versionId: version.id })
                }}
              />
            ))}
          </div>
        )}
        {versionsQuery.data.total > versions.length && (
          <p className="text-center text-xs text-muted-foreground">
            Showing the 100 most recent versions.
          </p>
        )}
        {downloadMutation.isError && (
          <p
            role="alert"
            className="rounded-lg border border-destructive/25 bg-destructive/5 p-3 text-sm text-destructive"
          >
            {modelErrorMessage(downloadMutation.error)}
          </p>
        )}
      </section>

      {appendOpen && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-black/55 p-4 backdrop-blur-[2px]">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="append-version-title"
            className="w-full max-w-xl rounded-xl border bg-background p-5 shadow-2xl sm:p-6"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 id="append-version-title" className="text-lg font-semibold">
                  Add a model version
                </h3>
                <p className="mt-1 text-sm text-muted-foreground">
                  Choose another successful run. The current versions will not
                  be changed.
                </p>
              </div>
              <Button
                type="button"
                size="icon-sm"
                variant="ghost"
                aria-label="Close add-version dialog"
                disabled={appendMutation.isPending}
                onClick={() => setAppendOpen(false)}
              >
                ×
              </Button>
            </div>
            {runsQuery.isPending ? (
              <p className="py-8 text-sm text-muted-foreground">
                Loading successful training runs…
              </p>
            ) : runsQuery.isError ? (
              <p role="alert" className="mt-4 text-sm text-destructive">
                {modelErrorMessage(runsQuery.error)}
              </p>
            ) : eligibleRuns.length === 0 ? (
              <p className="mt-5 rounded-lg border p-4 text-sm text-muted-foreground">
                No new successful runs with a verified artifact are available.
                Complete another experiment first.
              </p>
            ) : (
              <form
                className="mt-5 space-y-4"
                onSubmit={(event) => {
                  event.preventDefault()
                  appendMutation.mutate()
                }}
              >
                <div className="space-y-1.5">
                  <label
                    htmlFor="append-source-run"
                    className="text-sm font-medium"
                  >
                    Training run
                  </label>
                  <select
                    id="append-source-run"
                    required
                    value={selectedSourceRunId}
                    onChange={(event) => setSourceRunId(event.target.value)}
                    className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
                  >
                    <option value="" disabled>
                      Choose a successful run
                    </option>
                    {eligibleRuns.map((job) => (
                      <option key={job.id} value={job.id}>
                        {formatRunLabel(job)}
                      </option>
                    ))}
                  </select>
                </div>
                {appendMutation.isError && (
                  <p role="alert" className="text-sm text-destructive">
                    {modelErrorMessage(appendMutation.error)}
                  </p>
                )}
                <div className="flex justify-end gap-2 border-t pt-4">
                  <Button
                    type="button"
                    variant="outline"
                    disabled={appendMutation.isPending}
                    onClick={() => setAppendOpen(false)}
                  >
                    Cancel
                  </Button>
                  <Button
                    type="submit"
                    disabled={!selectedSourceRunId || appendMutation.isPending}
                  >
                    {appendMutation.isPending
                      ? "Adding version…"
                      : "Add version"}
                  </Button>
                </div>
              </form>
            )}
          </section>
        </div>
      )}
      <ResourceDeletionDialog
        key={
          deletionImpactQuery.data?.impact_token ??
          `${deletionTarget?.kind ?? "closed"}-${deletionTarget?.kind === "version" ? deletionTarget.versionId : modelId}`
        }
        open={Boolean(deletionTarget)}
        title={
          deletionTarget?.kind === "version"
            ? "Review version deletion"
            : "Review model deletion"
        }
        description={
          deletionTarget?.kind === "version"
            ? "This permanently removes the selected immutable version and its artifact files. The logical model and source training run remain."
            : "This permanently removes this model and all its registered versions and artifact files. The source experiment runs remain in your Experiments history."
        }
        impact={deletionImpactQuery.data as ResourceDeletionImpact | undefined}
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
          setDeletionTarget(null)
          setDeletionError(null)
        }}
        onRefresh={() => {
          setDeletionError(null)
          void deletionImpactQuery.refetch()
        }}
        onConfirm={() => void confirmRegistryDeletion()}
      />
    </div>
  )
}

function VersionCard({
  version,
  downloading,
  onDownload,
  onDelete,
}: {
  version: ModelVersion
  downloading: boolean
  onDownload: () => void
  onDelete: () => void
}) {
  const dependencies =
    asRecord(version.manifest_metadata.library_versions) ?? {}
  const metrics = versionTestMetrics(version)

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>Version {version.version_number}</CardTitle>
              <Badge variant="secondary" className="capitalize">
                {version.task_type}
              </Badge>
              <Badge variant="outline" className="capitalize">
                {version.matrix_format}
              </Badge>
            </div>
            <CardDescription>
              {algorithmLabel(version.algorithm_id)} · {version.dataset_name} v
              {version.dataset_version_number}
            </CardDescription>
            <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <CalendarClock className="size-3.5" aria-hidden="true" />{" "}
              Registered {formatDate(version.created_at)}
            </p>
          </div>
          <Button
            type="button"
            onClick={onDownload}
            disabled={downloading}
            className="shrink-0"
          >
            <Download aria-hidden="true" />{" "}
            {downloading ? "Preparing bundle…" : "Download bundle"}
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label={`Delete model version ${version.version_number}`}
            onClick={onDelete}
          >
            <Trash2 aria-hidden="true" />
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded-lg bg-muted/40 p-3">
            <p className="text-xs text-muted-foreground">Artifact size</p>
            <p className="mt-1 text-sm font-semibold tabular-nums">
              {formatBytes(version.artifact_size_bytes)}
            </p>
          </div>
          <div className="rounded-lg bg-muted/40 p-3">
            <p className="text-xs text-muted-foreground">Source training run</p>
            <Link
              to={`/training-jobs/${version.source_training_job_id}`}
              className="mt-1 inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
            >
              Open run <ArrowRight className="size-3" aria-hidden="true" />
            </Link>
          </div>
          <div className="rounded-lg bg-muted/40 p-3">
            <p className="text-xs text-muted-foreground">SHA-256</p>
            <p
              className="mt-1 truncate font-mono text-xs"
              title={version.artifact_sha256}
            >
              {version.artifact_sha256.slice(0, 16)}…
            </p>
          </div>
        </div>

        <div className="space-y-2">
          <h4 className="text-sm font-medium">Test-set evaluation</h4>
          {metrics.length ? (
            <div className="flex flex-wrap gap-2">
              {metrics.map(([metric, value]) => (
                <span
                  key={metric}
                  className="rounded-lg border px-2.5 py-1.5 text-xs"
                >
                  <span className="text-muted-foreground">
                    {metric.replaceAll("_", " ").toUpperCase()}
                  </span>{" "}
                  <strong className="tabular-nums">
                    {new Intl.NumberFormat(undefined, {
                      maximumFractionDigits: 4,
                    }).format(value)}
                  </strong>
                </span>
              ))}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">
              No saved test metrics are available for this version.
            </p>
          )}
        </div>

        <details className="rounded-lg border px-3 py-2">
          <summary className="cursor-pointer text-sm font-medium">
            Compatibility and dependencies
          </summary>
          <div className="mt-3 flex flex-wrap gap-2">
            {Object.entries(dependencies).map(
              ([packageName, packageVersion]) => (
                <span
                  key={packageName}
                  className="rounded-md bg-muted px-2 py-1 text-xs"
                >
                  {packageName} {String(packageVersion)}
                </span>
              )
            )}
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            Manifest{" "}
            {String(version.manifest_metadata.schema_version ?? "unknown")} ·
            skops {String(version.manifest_metadata.format ?? "")}
          </p>
        </details>
      </CardContent>
    </Card>
  )
}
