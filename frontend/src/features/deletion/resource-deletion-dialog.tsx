import { useState } from "react"
import { LoaderCircle, RefreshCw, ShieldAlert, Trash2 } from "lucide-react"

import { Button } from "@/components/ui/button"
import type { ResourceDeletionImpact } from "@/features/deletion/deletion-api"

function value(record: Record<string, unknown>, key: string) {
  const item = record[key]
  return typeof item === "string" || typeof item === "number"
    ? String(item)
    : "—"
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  const units = ["KiB", "MiB", "GiB", "TiB"]
  let result = bytes / 1024
  let unit = units[0]
  for (let index = 0; result >= 1024 && index < units.length - 1; index += 1) {
    result /= 1024
    unit = units[index + 1]
  }
  return `${new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 }).format(result)} ${unit}`
}

function formatDate(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return "Unknown date"
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date)
}

export function ResourceDeletionDialog({
  open,
  title,
  description,
  impact,
  isLoading,
  isFetching,
  isDeleting,
  loadError,
  deletionError,
  onClose,
  onRefresh,
  onConfirm,
}: {
  open: boolean
  title: string
  description: string
  impact?: ResourceDeletionImpact
  isLoading: boolean
  isFetching: boolean
  isDeleting: boolean
  loadError?: string
  deletionError?: string
  onClose: () => void
  onRefresh: () => void
  onConfirm: () => void
}) {
  const [confirmed, setConfirmed] = useState(false)
  if (!open) return null

  const blockers = impact?.blockers ?? []
  const experiments = impact?.experiments ?? []
  const models = impact?.models ?? []
  const versions = impact?.model_versions ?? []
  const deployments = impact?.deployments ?? []

  function close() {
    if (isDeleting) return
    setConfirmed(false)
    onClose()
  }

  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center bg-black/55 p-4 backdrop-blur-[2px]"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) close()
      }}
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="resource-delete-title"
        aria-describedby="resource-delete-description"
        className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-xl border bg-background p-5 shadow-2xl sm:p-6"
      >
        <div className="flex items-start gap-3">
          <div className="grid size-10 shrink-0 place-items-center rounded-lg bg-destructive/10 text-destructive">
            <ShieldAlert className="size-5" aria-hidden="true" />
          </div>
          <div className="min-w-0 flex-1">
            <h2 id="resource-delete-title" className="text-lg font-semibold">
              {title}
            </h2>
            <p
              id="resource-delete-description"
              className="mt-1 text-sm leading-6 text-muted-foreground"
            >
              {description}
            </p>
          </div>
          <Button
            type="button"
            size="icon-sm"
            variant="ghost"
            aria-label="Close deletion review"
            disabled={isDeleting}
            onClick={close}
          >
            ×
          </Button>
        </div>

        {isLoading ? (
          <div className="flex min-h-40 items-center justify-center gap-2 text-sm text-muted-foreground">
            <LoaderCircle className="size-4 animate-spin" /> Calculating
            deletion impact…
          </div>
        ) : loadError || !impact ? (
          <div className="mt-5 space-y-3 rounded-lg border p-4">
            <p role="alert" className="text-sm text-destructive">
              {loadError ?? "The deletion impact could not be loaded."}
            </p>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={onRefresh}
            >
              <RefreshCw aria-hidden="true" /> Retry impact check
            </Button>
          </div>
        ) : (
          <div className="mt-5 space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-lg border p-3">
                <p className="text-xs text-muted-foreground">Stored files</p>
                <p className="mt-1 text-xl font-semibold tabular-nums">
                  {impact.total_file_count}
                </p>
              </div>
              <div className="rounded-lg border p-3">
                <p className="text-xs text-muted-foreground">
                  Storage to remove
                </p>
                <p className="mt-1 text-xl font-semibold tabular-nums">
                  {formatBytes(impact.total_bytes)}
                </p>
              </div>
              <div className="rounded-lg border p-3">
                <p className="text-xs text-muted-foreground">
                  Affected versions
                </p>
                <p className="mt-1 text-xl font-semibold tabular-nums">
                  {versions.length}
                </p>
              </div>
            </div>

            {impact.dataset && (
              <div className="rounded-lg border p-3 text-sm">
                <p className="font-medium">Source dataset</p>
                <p className="mt-1 text-muted-foreground">
                  {value(impact.dataset, "name")} · version{" "}
                  {value(impact.dataset, "version_number")}
                </p>
              </div>
            )}

            {experiments.length > 0 && (
              <section className="space-y-2">
                <h3 className="text-sm font-semibold">Experiments affected</h3>
                <div className="divide-y rounded-lg border">
                  {experiments.map((experiment, index) => (
                    <div
                      key={value(experiment, "id") || index}
                      className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-sm"
                    >
                      <div>
                        <p className="font-medium">
                          {value(experiment, "algorithm_id").replaceAll(
                            "_",
                            " "
                          )}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {value(experiment, "task_type")} ·{" "}
                          {value(experiment, "status")}
                        </p>
                      </div>
                      <span className="text-xs text-muted-foreground">
                        {experiment.will_be_deleted === true
                          ? "Will be deleted"
                          : "Training run retained"}
                      </span>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {models.length > 0 && (
              <section className="space-y-2">
                <h3 className="text-sm font-semibold">Models affected</h3>
                <div className="divide-y rounded-lg border">
                  {models.map((model, index) => (
                    <div
                      key={value(model, "id") || index}
                      className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-sm"
                    >
                      <div>
                        <p className="font-medium">{value(model, "name")}</p>
                        <p className="text-xs text-muted-foreground">
                          {value(model, "versions_removed")} versions removed ·{" "}
                          {value(model, "versions_remaining")} remain
                        </p>
                      </div>
                      <span className="text-xs text-muted-foreground">
                        {model.will_be_deleted === true
                          ? "Model will be deleted"
                          : model.will_be_empty === true
                            ? "Model remains empty"
                            : "Model remains"}
                      </span>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {versions.length > 0 && (
              <section className="space-y-2">
                <h3 className="text-sm font-semibold">
                  Model versions and artifacts
                </h3>
                <div className="divide-y rounded-lg border">
                  {versions.map((version, index) => (
                    <div
                      key={value(version, "id") || index}
                      className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-sm"
                    >
                      <div>
                        <p className="font-medium">
                          {value(version, "model_name")} · v
                          {value(version, "version_number")}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {value(version, "algorithm_id").replaceAll("_", " ")}{" "}
                          · {value(version, "task_type")}
                        </p>
                      </div>
                      <span className="text-xs text-muted-foreground tabular-nums">
                        {formatBytes(
                          Number(version.artifact_size_bytes ?? 0) +
                            Number(version.manifest_size_bytes ?? 0)
                        )}
                      </span>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {deployments.length > 0 && (
              <section className="space-y-2">
                <h3 className="text-sm font-semibold">Deployments affected</h3>
                <div className="divide-y rounded-lg border">
                  {deployments.map((deployment) => (
                    <div
                      key={deployment.id}
                      className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-sm"
                    >
                      <div>
                        <p className="font-medium">{deployment.name}</p>
                        <p className="text-xs text-muted-foreground">
                          {deployment.model_name} · v{deployment.version_number}{" "}
                          · {deployment.status}
                        </p>
                      </div>
                      <span className="text-xs text-muted-foreground">
                        Will be deleted
                      </span>
                    </div>
                  ))}
                </div>
              </section>
            )}

            <section className="space-y-2">
              <h3 className="text-sm font-semibold">Files by type</h3>
              {impact.files_by_kind.map((file) => (
                <div
                  key={file.kind}
                  className="flex items-center justify-between gap-3 text-sm"
                >
                  <span className="text-muted-foreground">
                    {file.kind === "raw_upload"
                      ? "Original uploads"
                      : file.kind === "parquet_snapshot"
                        ? "Parquet snapshots"
                        : "Model artifacts and manifests"}
                  </span>
                  <span className="font-medium tabular-nums">
                    {file.file_count} · {formatBytes(file.total_bytes)}
                  </span>
                </div>
              ))}
            </section>

            {blockers.length > 0 && (
              <div className="space-y-2 rounded-lg border border-amber-500/35 bg-amber-500/10 p-3">
                <p className="text-sm font-semibold text-amber-900 dark:text-amber-200">
                  Deletion is blocked
                </p>
                {blockers.map((blocker, index) => (
                  <p
                    key={String(blocker.code ?? index)}
                    className="text-sm text-amber-900 dark:text-amber-100"
                  >
                    {String(
                      blocker.message ?? "An active resource prevents deletion."
                    )}
                  </p>
                ))}
              </div>
            )}

            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={isFetching || isDeleting}
              onClick={() => {
                setConfirmed(false)
                onRefresh()
              }}
            >
              {isFetching ? (
                <LoaderCircle className="size-3.5 animate-spin" />
              ) : (
                <RefreshCw aria-hidden="true" />
              )}
              Refresh impact
            </Button>
            <p className="text-xs text-muted-foreground">
              This confirmation expires {formatDate(impact.expires_at)}. Any
              change requires a new review.
            </p>
            {deletionError && (
              <p
                role="alert"
                className="rounded-lg border border-destructive/25 bg-destructive/5 px-3 py-2 text-sm text-destructive"
              >
                {deletionError}
              </p>
            )}
            {blockers.length === 0 && (
              <label className="flex items-start gap-2 rounded-lg border p-3 text-sm">
                <input
                  type="checkbox"
                  checked={confirmed}
                  onChange={(event) => setConfirmed(event.target.checked)}
                  className="mt-0.5 size-4 accent-destructive"
                />
                <span>
                  I understand this permanently deletes the selected resource
                  and the dependent versions and files listed above.
                </span>
              </label>
            )}
          </div>
        )}

        <div className="mt-6 flex flex-col-reverse justify-end gap-2 border-t pt-4 sm:flex-row">
          <Button
            type="button"
            variant="outline"
            disabled={isDeleting}
            onClick={close}
          >
            Cancel
          </Button>
          <Button
            type="button"
            variant="destructive"
            disabled={
              !impact ||
              isLoading ||
              isFetching ||
              isDeleting ||
              blockers.length > 0 ||
              !confirmed
            }
            onClick={onConfirm}
          >
            {isDeleting ? (
              <LoaderCircle className="size-4 animate-spin" />
            ) : (
              <Trash2 aria-hidden="true" />
            )}
            Permanently delete
          </Button>
        </div>
      </section>
    </div>
  )
}
