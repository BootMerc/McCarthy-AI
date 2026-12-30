import { useMemo, useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  CircleAlert,
  Clipboard,
  Copy,
  KeyRound,
  Plus,
  RefreshCw,
  Rocket,
  ShieldCheck,
  Terminal,
  Trash2,
  Zap,
} from "lucide-react"
import { Link, useNavigate, useParams } from "react-router"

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
  getDataset,
  getProfileColumns,
  type DatasetColumnProfile,
} from "@/features/datasets/datasets-api"
import {
  listModelVersions,
  listModels,
  type ModelVersion,
} from "@/features/models/models-api"
import {
  activateDeployment,
  createDeployment,
  createDeploymentAPIKey,
  deactivateDeployment,
  deploymentErrorMessage,
  getDeployment,
  listDeploymentAPIKeys,
  listDeployments,
  revokeDeploymentAPIKey,
  rotateDeploymentAPIKey,
  type Deployment,
  type DeploymentAPIKey,
  type DeploymentAPIKeySecret,
} from "@/features/deployments/deployments-api"

const NUMERIC_PROFILE_TYPES = new Set([
  "integer",
  "float",
  "int",
  "number",
  "numeric",
  "double",
])

type InputField = {
  name: string
  type: "number" | "string" | "unknown"
  sourceType: string
}

type OneTimeSecret = {
  key: string
  label: string
  action: "created" | "rotated"
}

function formatDate(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return "Unknown date"
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date)
}

function statusVariant(status: Deployment["status"]) {
  if (status === "active") return "default" as const
  if (status === "failed") return "destructive" as const
  return "secondary" as const
}

function keyStatusVariant(status: DeploymentAPIKey["status"]) {
  if (status === "active") return "default" as const
  if (status === "revoked" || status === "expired") return "outline" as const
  return "secondary" as const
}

function algorithmLabel(value: string) {
  return value
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ")
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null
}

function readFeatureNames(version: ModelVersion | undefined): string[] {
  const config = asRecord(version?.experiment_config)
  const features = config?.features
  if (!Array.isArray(features)) return []
  return features.flatMap((feature) => {
    const column = asRecord(feature)?.column
    return typeof column === "string" && column.length > 0 ? [column] : []
  })
}

function buildInputSchema(
  version: ModelVersion | undefined,
  columns: DatasetColumnProfile[]
): InputField[] {
  const names = readFeatureNames(version)
  return names.map((name) => {
    const profile = columns.find((column) => column.name === name)
    const sourceType = profile?.type ?? "unknown"
    const type = !profile
      ? "unknown"
      : NUMERIC_PROFILE_TYPES.has(sourceType.toLowerCase())
        ? "number"
        : "string"
    return { name, type, sourceType }
  })
}

function exampleRecord(fields: InputField[]) {
  return Object.fromEntries(
    fields.map((field) => [
      field.name,
      field.type === "number" ? 0 : field.type === "string" ? "example" : null,
    ])
  )
}

function shellQuote(value: string) {
  return `'${value.replaceAll("'", "'\\''")}'`
}

async function copyText(value: string): Promise<boolean> {
  if (!navigator.clipboard?.writeText) return false
  try {
    await navigator.clipboard.writeText(value)
    return true
  } catch {
    return false
  }
}

function EmptyState({
  title,
  description,
  action,
}: {
  title: string
  description: string
  action?: React.ReactNode
}) {
  return (
    <Card>
      <CardContent className="flex min-h-56 flex-col items-center justify-center px-6 text-center">
        <div className="grid size-11 place-items-center rounded-xl bg-muted text-muted-foreground">
          <Rocket className="size-5" aria-hidden="true" />
        </div>
        <h3 className="mt-4 text-base font-semibold">{title}</h3>
        <p className="mt-1 max-w-lg text-sm leading-6 text-muted-foreground">
          {description}
        </p>
        {action && <div className="mt-4">{action}</div>}
      </CardContent>
    </Card>
  )
}

function CreateDeploymentDialog({
  open,
  onClose,
  onCreated,
}: {
  open: boolean
  onClose: () => void
  onCreated: (deployment: Deployment) => void
}) {
  const [modelId, setModelId] = useState("")
  const [versionId, setVersionId] = useState("")
  const [name, setName] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const modelsQuery = useQuery({
    queryKey: ["models", "list"],
    queryFn: () => listModels(50, 0),
    enabled: open,
  })
  const models = modelsQuery.data?.items ?? []
  const selectedModelId = modelId || models[0]?.id || ""
  const selectedModel = models.find((model) => model.id === selectedModelId)
  const versionsQuery = useQuery({
    queryKey: ["models", selectedModelId, "versions"],
    queryFn: () => listModelVersions(selectedModelId, 100, 0),
    enabled: open && Boolean(selectedModelId),
  })
  const versions = versionsQuery.data?.items ?? []
  const selectedVersionId = versionId || versions[0]?.id || ""

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selectedVersionId || !name.trim()) return
    setBusy(true)
    setError(null)
    try {
      const deployment = await createDeployment({
        model_version_id: selectedVersionId,
        name: name.trim(),
      })
      onCreated(deployment)
    } catch (cause) {
      setError(deploymentErrorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center bg-black/55 p-4 backdrop-blur-[2px]"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose()
      }}
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="deployment-create-title"
        className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-xl border bg-background p-5 shadow-2xl sm:p-6"
      >
        <div className="flex items-start gap-3">
          <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary">
            <Rocket className="size-5" aria-hidden="true" />
          </div>
          <div className="min-w-0 flex-1">
            <h2 id="deployment-create-title" className="text-lg font-semibold">
              Create deployment
            </h2>
            <p className="mt-1 text-sm leading-6 text-muted-foreground">
              Choose an immutable model version and give this deployment a
              distinct name. It will start inactive until its preflight passes.
            </p>
          </div>
          <Button
            type="button"
            size="icon-sm"
            variant="ghost"
            aria-label="Close deployment creation"
            disabled={busy}
            onClick={onClose}
          >
            ×
          </Button>
        </div>

        {modelsQuery.isPending ? (
          <p className="py-10 text-center text-sm text-muted-foreground">
            Loading registered models…
          </p>
        ) : modelsQuery.isError ? (
          <div className="mt-5 space-y-3">
            <p role="alert" className="text-sm text-destructive">
              Registered models could not be loaded. Try again.
            </p>
            <Button
              type="button"
              variant="outline"
              onClick={() => void modelsQuery.refetch()}
            >
              Retry
            </Button>
          </div>
        ) : models.length === 0 ? (
          <div className="mt-5 rounded-lg border p-4">
            <p className="text-sm font-medium">No registered models yet</p>
            <p className="mt-1 text-sm text-muted-foreground">
              Register a successful training run before creating a deployment.
            </p>
            <Button asChild className="mt-3" variant="outline" size="sm">
              <Link to="/models">Open model registry</Link>
            </Button>
          </div>
        ) : (
          <form
            className="mt-5 space-y-4"
            onSubmit={(event) => void submit(event)}
          >
            <div className="space-y-1.5">
              <label htmlFor="deployment-model" className="text-sm font-medium">
                Registered model
              </label>
              <select
                id="deployment-model"
                value={selectedModelId}
                onChange={(event) => {
                  setModelId(event.target.value)
                  setVersionId("")
                  setError(null)
                }}
                className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
              >
                {models.map((model) => (
                  <option key={model.id} value={model.id}>
                    {model.name} · {model.version_count}{" "}
                    {model.version_count === 1 ? "version" : "versions"}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="deployment-version"
                className="text-sm font-medium"
              >
                Immutable model version
              </label>
              {versionsQuery.isPending ? (
                <p className="rounded-lg border px-3 py-2.5 text-sm text-muted-foreground">
                  Loading model versions…
                </p>
              ) : versionsQuery.isError ? (
                <div className="flex items-center justify-between gap-3 rounded-lg border p-3">
                  <p className="text-sm text-destructive">
                    Model versions could not be loaded.
                  </p>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => void versionsQuery.refetch()}
                  >
                    Retry
                  </Button>
                </div>
              ) : versions.length === 0 ? (
                <p className="rounded-lg border px-3 py-2.5 text-sm text-muted-foreground">
                  This model has no registered versions yet.
                </p>
              ) : (
                <select
                  id="deployment-version"
                  value={selectedVersionId}
                  onChange={(event) => setVersionId(event.target.value)}
                  className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
                >
                  {versions.map((version) => (
                    <option key={version.id} value={version.id}>
                      Version {version.version_number} ·{" "}
                      {algorithmLabel(version.algorithm_id)} ·{" "}
                      {version.task_type}
                    </option>
                  ))}
                </select>
              )}
            </div>

            <div className="space-y-1.5">
              <label htmlFor="deployment-name" className="text-sm font-medium">
                Deployment name
              </label>
              <input
                id="deployment-name"
                required
                maxLength={120}
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder={
                  selectedModel
                    ? `${selectedModel.name} production`
                    : "Customer conversion production"
                }
                className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
              />
            </div>

            {error && (
              <p
                role="alert"
                className="rounded-lg border border-destructive/30 p-3 text-sm text-destructive"
              >
                {error}
              </p>
            )}
            <div className="flex flex-col-reverse gap-2 border-t pt-4 sm:flex-row sm:justify-end">
              <Button
                type="button"
                variant="outline"
                disabled={busy}
                onClick={onClose}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                disabled={
                  !selectedVersionId ||
                  !name.trim() ||
                  busy ||
                  versionsQuery.isPending
                }
              >
                {busy ? "Creating deployment…" : "Create inactive deployment"}
              </Button>
            </div>
          </form>
        )}
      </section>
    </div>
  )
}

export function DeploymentsPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [createOpen, setCreateOpen] = useState(false)
  const deploymentsQuery = useQuery({
    queryKey: ["deployments", "list", 100, 0],
    queryFn: () => listDeployments(100, 0),
  })
  const deployments = deploymentsQuery.data?.items ?? []
  const activeCount = deployments.filter(
    (item) => item.status === "active"
  ).length
  const inactiveCount = deployments.filter(
    (item) => item.status !== "active"
  ).length

  return (
    <div className="space-y-7">
      <section className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <p className="text-sm font-medium text-primary">Model delivery</p>
          <h2 className="text-3xl font-semibold tracking-tight">Deployments</h2>
          <p className="max-w-2xl text-sm leading-6 text-muted-foreground">
            Activate verified model versions, manage deployment-scoped API keys,
            and publish a stable one-record prediction endpoint.
          </p>
        </div>
        <Button type="button" onClick={() => setCreateOpen(true)}>
          <Plus aria-hidden="true" /> Create deployment
        </Button>
      </section>

      <section className="grid gap-3 sm:grid-cols-3">
        <Card>
          <CardContent className="flex items-center gap-3 py-4">
            <div className="grid size-9 place-items-center rounded-lg bg-muted text-muted-foreground">
              <Rocket className="size-4" aria-hidden="true" />
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Total deployments</p>
              <p className="text-xl font-semibold tabular-nums">
                {deploymentsQuery.data?.total ??
                  (deploymentsQuery.isPending ? "…" : "—")}
              </p>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex items-center gap-3 py-4">
            <div className="grid size-9 place-items-center rounded-lg bg-primary/10 text-primary">
              <Activity className="size-4" aria-hidden="true" />
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Active</p>
              <p className="text-xl font-semibold tabular-nums">
                {deploymentsQuery.isPending ? "…" : activeCount}
              </p>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex items-center gap-3 py-4">
            <div className="grid size-9 place-items-center rounded-lg bg-muted text-muted-foreground">
              <ShieldCheck className="size-4" aria-hidden="true" />
            </div>
            <div>
              <p className="text-xs text-muted-foreground">
                Inactive or failed
              </p>
              <p className="text-xl font-semibold tabular-nums">
                {deploymentsQuery.isPending ? "…" : inactiveCount}
              </p>
            </div>
          </CardContent>
        </Card>
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold">Your deployments</h3>
            <p className="text-sm text-muted-foreground">
              Each deployment is pinned to one immutable model version.
            </p>
          </div>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => void deploymentsQuery.refetch()}
            disabled={deploymentsQuery.isFetching}
          >
            <RefreshCw
              className={deploymentsQuery.isFetching ? "animate-spin" : ""}
              aria-hidden="true"
            />{" "}
            Refresh
          </Button>
        </div>

        {deploymentsQuery.isPending ? (
          <Card>
            <CardContent className="py-10 text-center text-sm text-muted-foreground">
              Loading deployments…
            </CardContent>
          </Card>
        ) : deploymentsQuery.isError ? (
          <Card>
            <CardContent className="space-y-3 py-8">
              <p role="alert" className="text-sm text-destructive">
                Your deployments could not be loaded. Check your connection and
                retry.
              </p>
              <Button
                type="button"
                variant="outline"
                onClick={() => void deploymentsQuery.refetch()}
              >
                Retry
              </Button>
            </CardContent>
          </Card>
        ) : deployments.length === 0 ? (
          <EmptyState
            title="No deployments yet"
            description="Create a deployment from a registered model version. It stays inactive until the server verifies the artifact and its input pipeline."
            action={
              <div className="flex flex-wrap justify-center gap-2">
                <Button type="button" onClick={() => setCreateOpen(true)}>
                  <Plus aria-hidden="true" /> Create deployment
                </Button>
                <Button asChild variant="outline">
                  <Link to="/models">Open model registry</Link>
                </Button>
              </div>
            }
          />
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {deployments.map((deployment) => (
              <DeploymentCard key={deployment.id} deployment={deployment} />
            ))}
          </div>
        )}
        {deploymentsQuery.data &&
          deploymentsQuery.data.total > deployments.length && (
            <p className="text-center text-xs text-muted-foreground">
              Showing the first {deployments.length} deployments.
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
            <p className="text-sm font-medium">Verified activation</p>
            <p className="mt-1 text-xs leading-5 text-muted-foreground">
              A deployment becomes active only after the saved artifact passes
              integrity checks and a synthetic input self-check.
            </p>
          </div>
        </div>
        <div className="flex items-start gap-2">
          <KeyRound
            className="mt-0.5 size-4 shrink-0 text-primary"
            aria-hidden="true"
          />
          <div>
            <p className="text-sm font-medium">Deployment-scoped keys</p>
            <p className="mt-1 text-xs leading-5 text-muted-foreground">
              Plaintext keys are revealed only at creation or rotation. The
              server stores only a pepper-keyed digest.
            </p>
          </div>
        </div>
      </div>

      <CreateDeploymentDialog
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        onCreated={async (deployment) => {
          setCreateOpen(false)
          await queryClient.invalidateQueries({
            queryKey: ["deployments", "list"],
          })
          navigate(`/deployments/${deployment.id}`)
        }}
      />
    </div>
  )
}

function DeploymentCard({ deployment }: { deployment: Deployment }) {
  return (
    <Card className="h-full">
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 space-y-1">
            <CardTitle className="truncate">{deployment.name}</CardTitle>
            <CardDescription className="line-clamp-2">
              {deployment.model_name} · Version{" "}
              {deployment.model_version_number}
            </CardDescription>
          </div>
          <Badge
            variant={statusVariant(deployment.status)}
            className="capitalize"
          >
            {deployment.status}
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="mt-auto space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
          <span>
            {deployment.status === "active"
              ? `Activated ${formatDate(deployment.activated_at ?? deployment.updated_at)}`
              : `Updated ${formatDate(deployment.updated_at)}`}
          </span>
          <span>Created {formatDate(deployment.created_at)}</span>
        </div>
        <Button asChild variant="outline" className="w-full">
          <Link to={`/deployments/${deployment.id}`}>
            Manage deployment <ArrowRight aria-hidden="true" />
          </Link>
        </Button>
      </CardContent>
    </Card>
  )
}

export function DeploymentDetailPage() {
  const { deploymentId = "" } = useParams()
  const queryClient = useQueryClient()
  const [lifecycleBusy, setLifecycleBusy] = useState(false)
  const [lifecycleError, setLifecycleError] = useState<string | null>(null)
  const [keyLabel, setKeyLabel] = useState("Default key")
  const [keyBusy, setKeyBusy] = useState(false)
  const [keyError, setKeyError] = useState<string | null>(null)
  const [oneTimeSecret, setOneTimeSecret] = useState<OneTimeSecret | null>(null)
  const [revokeTarget, setRevokeTarget] = useState<string | null>(null)
  const [copyFeedback, setCopyFeedback] = useState<string | null>(null)

  const deploymentQuery = useQuery({
    queryKey: ["deployments", "detail", deploymentId],
    queryFn: () => getDeployment(deploymentId),
    enabled: Boolean(deploymentId),
  })
  const deployment = deploymentQuery.data
  const keysQuery = useQuery({
    queryKey: ["deployments", deploymentId, "api-keys"],
    queryFn: () => listDeploymentAPIKeys(deploymentId, 100, 0),
    enabled: Boolean(deploymentId),
  })
  const versionsQuery = useQuery({
    queryKey: ["models", deployment?.model_id, "versions"],
    queryFn: () => listModelVersions(deployment!.model_id, 100, 0),
    enabled: Boolean(deployment?.model_id),
  })
  const modelVersion = versionsQuery.data?.items.find(
    (version) => version.id === deployment?.model_version_id
  )
  const datasetQuery = useQuery({
    queryKey: ["datasets", modelVersion?.dataset_id],
    queryFn: () => getDataset(modelVersion!.dataset_id),
    enabled: Boolean(modelVersion?.dataset_id),
  })
  const datasetVersion = datasetQuery.data?.versions.find(
    (version) => version.id === modelVersion?.dataset_version_id
  )
  const inputFields = useMemo(
    () =>
      buildInputSchema(
        modelVersion,
        datasetVersion ? getProfileColumns(datasetVersion) : []
      ),
    [modelVersion, datasetVersion]
  )
  const example = useMemo(() => exampleRecord(inputFields), [inputFields])
  const predictionUrl =
    typeof window === "undefined"
      ? `/api/v1/deployments/${deploymentId}/predict`
      : new URL(
          `/api/v1/deployments/${deploymentId}/predict`,
          window.location.origin
        ).toString()
  const exampleJson = JSON.stringify(example, null, 2)
  const curlExample = [
    `curl -X POST "${predictionUrl}"`,
    `-H "Authorization: Bearer YOUR_API_KEY"`,
    `-H "Content-Type: application/json"`,
    `-d ${shellQuote(JSON.stringify(example))}`,
  ].join(" ")

  async function refreshDeployment() {
    await Promise.all([
      queryClient.invalidateQueries({
        queryKey: ["deployments", "detail", deploymentId],
      }),
      queryClient.invalidateQueries({ queryKey: ["deployments", "list"] }),
    ])
  }

  async function handleLifecycleAction() {
    if (!deployment) return
    setLifecycleBusy(true)
    setLifecycleError(null)
    try {
      if (deployment.status === "active") {
        await deactivateDeployment(deployment.id)
      } else {
        await activateDeployment(deployment.id)
      }
      await refreshDeployment()
    } catch (cause) {
      setLifecycleError(deploymentErrorMessage(cause))
    } finally {
      setLifecycleBusy(false)
    }
  }

  async function handleCreateKey(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!deployment || !keyLabel.trim()) return
    setKeyBusy(true)
    setKeyError(null)
    setCopyFeedback(null)
    try {
      const result = await createDeploymentAPIKey(
        deployment.id,
        keyLabel.trim()
      )
      setOneTimeSecret({
        key: result.key,
        label: result.label,
        action: "created",
      })
      setKeyLabel("Default key")
      await queryClient.invalidateQueries({
        queryKey: ["deployments", deploymentId, "api-keys"],
      })
    } catch (cause) {
      setKeyError(deploymentErrorMessage(cause))
    } finally {
      setKeyBusy(false)
    }
  }

  async function handleRotateKey(key: DeploymentAPIKey) {
    if (!deployment) return
    setKeyBusy(true)
    setKeyError(null)
    setCopyFeedback(null)
    try {
      const result: DeploymentAPIKeySecret = await rotateDeploymentAPIKey(
        deployment.id,
        key.id
      )
      setOneTimeSecret({
        key: result.key,
        label: result.label,
        action: "rotated",
      })
      await queryClient.invalidateQueries({
        queryKey: ["deployments", deploymentId, "api-keys"],
      })
    } catch (cause) {
      setKeyError(deploymentErrorMessage(cause))
    } finally {
      setKeyBusy(false)
    }
  }

  async function handleRevokeKey(keyId: string) {
    if (!deployment) return
    setKeyBusy(true)
    setKeyError(null)
    try {
      await revokeDeploymentAPIKey(deployment.id, keyId)
      setRevokeTarget(null)
      await queryClient.invalidateQueries({
        queryKey: ["deployments", deploymentId, "api-keys"],
      })
    } catch (cause) {
      setKeyError(deploymentErrorMessage(cause))
    } finally {
      setKeyBusy(false)
    }
  }

  async function handleCopy(value: string, label: string) {
    const copied = await copyText(value)
    setCopyFeedback(
      copied
        ? `${label} copied.`
        : "Clipboard access is unavailable. Select and copy the text manually."
    )
  }

  if (deploymentQuery.isPending) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-muted-foreground">
          Loading deployment…
        </CardContent>
      </Card>
    )
  }
  if (deploymentQuery.isError || !deployment) {
    return (
      <div className="space-y-4">
        <Button asChild variant="ghost" size="sm">
          <Link to="/deployments">
            <ArrowLeft aria-hidden="true" /> Back to deployments
          </Link>
        </Button>
        <Card>
          <CardContent className="space-y-3 py-8">
            <p role="alert" className="text-sm text-destructive">
              This deployment could not be loaded. It may have been deleted or
              you may not have access.
            </p>
            <Button
              type="button"
              variant="outline"
              onClick={() => void deploymentQuery.refetch()}
            >
              Retry
            </Button>
          </CardContent>
        </Card>
      </div>
    )
  }

  return (
    <div className="space-y-7">
      <Button asChild variant="ghost" size="sm" className="-ml-2">
        <Link to="/deployments">
          <ArrowLeft aria-hidden="true" /> Back to deployments
        </Link>
      </Button>

      <section className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0 space-y-2">
          <p className="text-sm font-medium text-primary">Deployment details</p>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-3xl font-semibold tracking-tight">
              {deployment.name}
            </h2>
            <Badge
              variant={statusVariant(deployment.status)}
              className="capitalize"
            >
              {deployment.status}
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            {deployment.model_name} · Version {deployment.model_version_number}{" "}
            ·{" "}
            {modelVersion
              ? algorithmLabel(modelVersion.algorithm_id)
              : "Registered model"}
          </p>
          <p className="text-xs text-muted-foreground">
            Created {formatDate(deployment.created_at)} · Updated{" "}
            {formatDate(deployment.updated_at)}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant={deployment.status === "active" ? "outline" : "default"}
            onClick={() => void handleLifecycleAction()}
            disabled={lifecycleBusy}
          >
            {deployment.status === "active" ? (
              <>
                <Zap aria-hidden="true" />{" "}
                {lifecycleBusy ? "Deactivating…" : "Deactivate"}
              </>
            ) : (
              <>
                <Rocket aria-hidden="true" />{" "}
                {lifecycleBusy ? "Running preflight…" : "Activate deployment"}
              </>
            )}
          </Button>
          <Button
            type="button"
            variant="outline"
            onClick={() => void refreshDeployment()}
          >
            <RefreshCw aria-hidden="true" /> Refresh
          </Button>
        </div>
      </section>

      {lifecycleError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive"
        >
          <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <span>{lifecycleError}</span>
        </div>
      )}

      <section className="grid gap-3 sm:grid-cols-3">
        <Card>
          <CardContent className="py-4">
            <p className="text-xs text-muted-foreground">Bound model version</p>
            <p className="mt-1 font-semibold">
              {deployment.model_name} · v{deployment.model_version_number}
            </p>
            <p
              className="mt-1 truncate font-mono text-[11px] text-muted-foreground"
              title={deployment.model_version_id}
            >
              {deployment.model_version_id}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-4">
            <p className="text-xs text-muted-foreground">Activated at</p>
            <p className="mt-1 font-semibold">
              {deployment.activated_at
                ? formatDate(deployment.activated_at)
                : "Not activated"}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-4">
            <p className="text-xs text-muted-foreground">Deactivated at</p>
            <p className="mt-1 font-semibold">
              {deployment.deactivated_at
                ? formatDate(deployment.deactivated_at)
                : "—"}
            </p>
          </CardContent>
        </Card>
      </section>

      <section className="space-y-3">
        <div className="space-y-1">
          <h3 className="text-lg font-semibold">API keys</h3>
          <p className="text-sm text-muted-foreground">
            Create, rotate and revoke keys dedicated to this deployment. Key
            secrets are never available from the list.
          </p>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Create an API key</CardTitle>
            <CardDescription>
              The new secret is displayed once. Copy and store it before closing
              the reveal.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="flex flex-col gap-2 sm:flex-row sm:items-end"
              onSubmit={(event) => void handleCreateKey(event)}
            >
              <div className="min-w-0 flex-1 space-y-1.5">
                <label
                  htmlFor="deployment-key-label"
                  className="text-sm font-medium"
                >
                  Key label
                </label>
                <input
                  id="deployment-key-label"
                  value={keyLabel}
                  maxLength={80}
                  required
                  onChange={(event) => setKeyLabel(event.target.value)}
                  className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30"
                />
              </div>
              <Button
                type="submit"
                disabled={keyBusy || !keyLabel.trim() || Boolean(oneTimeSecret)}
              >
                <Plus aria-hidden="true" />{" "}
                {keyBusy ? "Creating…" : "Create key"}
              </Button>
            </form>
            {keyError && (
              <p role="alert" className="mt-3 text-sm text-destructive">
                {keyError}
              </p>
            )}
            {copyFeedback && (
              <p role="status" className="mt-3 text-xs text-muted-foreground">
                {copyFeedback}
              </p>
            )}
          </CardContent>
        </Card>

        {oneTimeSecret && (
          <Card className="border-primary/40">
            <CardHeader>
              <CardTitle>
                {oneTimeSecret.action === "created"
                  ? "New API key — copy it now"
                  : "Rotated API key — copy the successor"}
              </CardTitle>
              <CardDescription>
                This is the only time the secret will be shown. Dismissing this
                panel permanently hides it from the interface.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <p className="text-sm font-medium">{oneTimeSecret.label}</p>
              <div className="flex flex-col gap-2 sm:flex-row">
                <code
                  aria-label="One-time API key"
                  className="min-w-0 flex-1 overflow-x-auto rounded-lg border bg-muted/40 p-3 text-xs break-all"
                >
                  {oneTimeSecret.key}
                </code>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => void handleCopy(oneTimeSecret.key, "API key")}
                >
                  <Copy aria-hidden="true" /> Copy key
                </Button>
              </div>
              <div className="flex flex-col gap-2 border-t pt-3 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-xs text-muted-foreground">
                  Store this key in your application's secret manager. It cannot
                  be recovered later.
                </p>
                <Button
                  type="button"
                  onClick={() => {
                    setOneTimeSecret(null)
                    setCopyFeedback(null)
                  }}
                >
                  Done — hide secret
                </Button>
              </div>
            </CardContent>
          </Card>
        )}

        {keysQuery.isPending ? (
          <Card>
            <CardContent className="py-8 text-sm text-muted-foreground">
              Loading API keys…
            </CardContent>
          </Card>
        ) : keysQuery.isError ? (
          <Card>
            <CardContent className="space-y-3 py-7">
              <p role="alert" className="text-sm text-destructive">
                API keys could not be loaded.
              </p>
              <Button
                type="button"
                variant="outline"
                onClick={() => void keysQuery.refetch()}
              >
                Retry
              </Button>
            </CardContent>
          </Card>
        ) : (keysQuery.data?.items.length ?? 0) === 0 ? (
          <Card>
            <CardContent className="py-8 text-center text-sm text-muted-foreground">
              No API keys have been created for this deployment.
            </CardContent>
          </Card>
        ) : (
          <div className="overflow-hidden rounded-xl border bg-card">
            <div className="hidden grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_auto_auto] items-center gap-3 border-b bg-muted/30 px-4 py-2 text-xs font-medium text-muted-foreground md:grid">
              <span>Key</span>
              <span>Created / expiry</span>
              <span>Status</span>
              <span>Actions</span>
            </div>
            <div className="divide-y">
              {keysQuery.data!.items.map((key) => (
                <div
                  key={key.id}
                  className="flex flex-col gap-3 px-4 py-4 md:grid md:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_auto_auto] md:items-center"
                >
                  <div className="min-w-0 space-y-1">
                    <p className="truncate text-sm font-medium">{key.label}</p>
                    <p className="font-mono text-xs text-muted-foreground">
                      {key.prefix}…
                    </p>
                  </div>
                  <div className="space-y-1 text-xs text-muted-foreground">
                    <p>Created {formatDate(key.created_at)}</p>
                    <p>
                      {key.expires_at
                        ? `Expires ${formatDate(key.expires_at)}`
                        : "No expiry"}
                    </p>
                  </div>
                  <Badge
                    variant={keyStatusVariant(key.status)}
                    className="w-fit capitalize"
                  >
                    {key.status}
                  </Badge>
                  <div className="flex flex-wrap items-center gap-2 md:justify-end">
                    {revokeTarget === key.id ? (
                      <>
                        <span className="text-xs text-muted-foreground">
                          Revoke this key?
                        </span>
                        <Button
                          type="button"
                          size="sm"
                          variant="destructive"
                          disabled={keyBusy || Boolean(oneTimeSecret)}
                          onClick={() => void handleRevokeKey(key.id)}
                        >
                          Confirm
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={keyBusy || Boolean(oneTimeSecret)}
                          onClick={() => setRevokeTarget(null)}
                        >
                          Cancel
                        </Button>
                      </>
                    ) : (
                      <>
                        {key.status === "active" && (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={keyBusy || Boolean(oneTimeSecret)}
                            onClick={() => void handleRotateKey(key)}
                          >
                            Rotate
                          </Button>
                        )}
                        {(key.status === "active" ||
                          key.status === "grace") && (
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            disabled={keyBusy || Boolean(oneTimeSecret)}
                            onClick={() => {
                              setKeyError(null)
                              setRevokeTarget(key.id)
                            }}
                          >
                            <Trash2 aria-hidden="true" /> Revoke
                          </Button>
                        )}
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      <section className="space-y-3">
        <div className="space-y-1">
          <h3 className="text-lg font-semibold">Prediction endpoint</h3>
          <p className="text-sm text-muted-foreground">
            The versioned endpoint accepts one JSON object containing the raw
            input features. Batch requests are not supported.
          </p>
        </div>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Terminal className="size-4" aria-hidden="true" /> Endpoint URL
            </CardTitle>
            <CardDescription>
              Use a key created for this deployment in the Authorization header.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-col gap-2 sm:flex-row">
              <code className="min-w-0 flex-1 overflow-x-auto rounded-lg border bg-muted/40 p-3 text-xs">
                POST {predictionUrl}
              </code>
              <Button
                type="button"
                variant="outline"
                onClick={() => void handleCopy(predictionUrl, "Prediction URL")}
              >
                <Copy aria-hidden="true" /> Copy URL
              </Button>
            </div>
            <p className="text-xs text-muted-foreground">
              Authentication: <code>Authorization: Bearer YOUR_API_KEY</code> ·
              Content type: <code>application/json</code>
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Request schema</CardTitle>
            <CardDescription>
              These are the original feature columns used to train the selected
              immutable model version. Do not send the target column or
              transformed one-hot column names.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {versionsQuery.isPending || datasetQuery.isPending ? (
              <p className="text-sm text-muted-foreground">
                Loading the saved model input schema…
              </p>
            ) : versionsQuery.isError ||
              datasetQuery.isError ||
              !modelVersion ||
              !datasetVersion ? (
              <p role="alert" className="text-sm text-muted-foreground">
                The original dataset profile for this model version is no longer
                available. The API still validates requests against the verified
                fitted pipeline; consult the original experiment configuration
                for the raw feature names and types.
              </p>
            ) : inputFields.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No raw feature schema was found in the registered experiment
                configuration.
              </p>
            ) : (
              <div className="overflow-hidden rounded-lg border">
                <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-3 bg-muted/30 px-3 py-2 text-xs font-medium text-muted-foreground">
                  <span>Feature</span>
                  <span>JSON type</span>
                </div>
                {inputFields.map((field) => (
                  <div
                    key={field.name}
                    className="grid grid-cols-[minmax(0,1fr)_auto] gap-3 border-t px-3 py-2.5 text-sm"
                  >
                    <div className="min-w-0">
                      <p className="truncate font-mono">{field.name}</p>
                      <p className="text-xs text-muted-foreground">
                        Source column: {field.sourceType}
                      </p>
                    </div>
                    <span className="font-mono text-xs text-muted-foreground">
                      {field.type === "unknown"
                        ? "unknown"
                        : `${field.type} | null`}
                    </span>
                  </div>
                ))}
              </div>
            )}
            <p className="text-xs text-muted-foreground">
              The API requires every listed feature and rejects unknown fields.
              A feature may be <code>null</code> when the fitted imputer
              supports missing values.
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Example request</CardTitle>
            <CardDescription>
              Replace the placeholder values with values matching the original
              feature types. Keep your key outside source control.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex items-center justify-between gap-3">
              <p className="text-xs font-medium text-muted-foreground">
                JSON body
              </p>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() =>
                  void handleCopy(exampleJson, "JSON request body")
                }
              >
                <Clipboard aria-hidden="true" /> Copy JSON
              </Button>
            </div>
            <pre className="overflow-x-auto rounded-lg border bg-muted/40 p-3 text-xs leading-6">
              <code>{exampleJson}</code>
            </pre>
            <div className="flex items-center justify-between gap-3">
              <p className="text-xs font-medium text-muted-foreground">cURL</p>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => void handleCopy(curlExample, "cURL example")}
              >
                <Copy aria-hidden="true" /> Copy cURL
              </Button>
            </div>
            <pre className="overflow-x-auto rounded-lg border bg-muted/40 p-3 text-xs leading-6">
              <code>{curlExample}</code>
            </pre>
            {copyFeedback && (
              <p role="status" className="text-xs text-muted-foreground">
                {copyFeedback}
              </p>
            )}
          </CardContent>
        </Card>
      </section>

      <div className="rounded-xl border bg-muted/20 p-4">
        <div className="flex items-start gap-2">
          <ShieldCheck
            className="mt-0.5 size-4 shrink-0 text-primary"
            aria-hidden="true"
          />
          <div className="space-y-1">
            <p className="text-sm font-medium">Secret handling</p>
            <p className="text-xs leading-5 text-muted-foreground">
              The API key is shown only in the create or rotate response and is
              not included in key-list results. Store it in a secret manager. If
              it is lost, rotate it and securely replace the old value in your
              client.
            </p>
          </div>
        </div>
      </div>

      {copyFeedback && !oneTimeSecret && (
        <p role="status" className="sr-only">
          {copyFeedback}
        </p>
      )}
    </div>
  )
}

export { buildInputSchema, exampleRecord }
