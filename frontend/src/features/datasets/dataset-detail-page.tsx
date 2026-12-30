import { useRef, useState, type ChangeEvent, type FormEvent } from "react"
import {
  ArrowLeft,
  CheckCircle2,
  Clock3,
  LoaderCircle,
  RefreshCw,
  Save,
  ShieldAlert,
  Trash2,
  UploadCloud,
} from "lucide-react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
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
  datasetErrorMessage,
  DatasetDeletionError,
  deleteDataset,
  formatBytes,
  formatCount,
  formatDate,
  getDataset,
  getDatasetDeletionImpact,
  getDatasetLimits,
  getDatasetPreview,
  getProfileColumns,
  renameDataset,
  uploadDatasetVersion,
} from "@/features/datasets/datasets-api"
import { DatasetExplorer } from "@/features/datasets/dataset-explorer"
import type { DatasetVersion } from "@/features/datasets/datasets-api"

function VersionStatus({ status }: { status: DatasetVersion["status"] }) {
  const styles = {
    queued:
      "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300",
    processing:
      "border-blue-500/30 bg-blue-500/10 text-blue-700 dark:text-blue-300",
    ready:
      "border-emerald-600/25 bg-emerald-600/10 text-emerald-700 dark:text-emerald-300",
    failed: "border-destructive/25 bg-destructive/10 text-destructive",
  }
  const labels = {
    queued: "Queued",
    processing: "Processing",
    ready: "Ready",
    failed: "Failed",
  }
  return (
    <Badge variant="outline" className={styles[status]}>
      {status === "processing" && (
        <LoaderCircle className="size-3 animate-spin" />
      )}{" "}
      {labels[status]}
    </Badge>
  )
}

function formatCell(value: string | number | boolean | null) {
  if (value === null) return "NULL"
  if (typeof value === "boolean") return value ? "true" : "false"
  return String(value)
}

function failedVersionMessage(code: string | null) {
  const messages: Record<string, string> = {
    malformed_csv:
      "The CSV structure is invalid. Check the row widths, quoting, and headers.",
    unsupported_file_content:
      "The file contents do not match a supported CSV or Excel format.",
    dataset_too_many_rows: "The dataset exceeds the configured row limit.",
    dataset_too_many_columns:
      "The dataset exceeds the configured column limit.",
    raw_file_integrity_failed:
      "The original file changed while it was being processed.",
  }
  return code
    ? (messages[code] ?? `Processing failed (${code}).`)
    : "Dataset processing failed. Upload a new version to try again."
}

export function DatasetDetailPage() {
  const { datasetId = "" } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const versionInputRef = useRef<HTMLInputElement>(null)
  const [name, setName] = useState<string | null>(null)
  const [selectedVersionId, setSelectedVersionId] = useState<string | null>(
    null
  )
  const [renameError, setRenameError] = useState<string | null>(null)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [renameMessage, setRenameMessage] = useState<string | null>(null)
  const [deletionOpen, setDeletionOpen] = useState(false)
  const [deletionConfirmed, setDeletionConfirmed] = useState(false)
  const [deletionError, setDeletionError] = useState<string | null>(null)

  const datasetQuery = useQuery({
    queryKey: ["datasets", datasetId],
    queryFn: () => getDataset(datasetId),
    enabled: Boolean(datasetId),
    refetchInterval: (query) =>
      query.state.data?.versions.some(
        (version) =>
          version.status === "queued" || version.status === "processing"
      )
        ? 2500
        : false,
  })
  const limitsQuery = useQuery({
    queryKey: ["datasets", "limits"],
    queryFn: getDatasetLimits,
  })
  const deletionImpactQuery = useQuery({
    queryKey: ["datasets", datasetId, "deletion-impact"],
    queryFn: () => getDatasetDeletionImpact(datasetId),
    enabled: Boolean(datasetId && deletionOpen),
    staleTime: 0,
    refetchOnWindowFocus: false,
  })

  const versions = datasetQuery.data?.versions ?? []
  const selectedVersion =
    versions.find((version) => version.id === selectedVersionId) ?? versions[0]
  const previewQuery = useQuery({
    queryKey: ["datasets", datasetId, "preview", selectedVersion?.id],
    queryFn: () => getDatasetPreview(datasetId, selectedVersion!.id, 20),
    enabled: Boolean(datasetId && selectedVersion?.status === "ready"),
  })

  const displayName = name ?? datasetQuery.data?.name ?? ""
  const renameMutation = useMutation({
    mutationFn: (nextName: string) => renameDataset(datasetId, nextName),
    onSuccess: async (updated) => {
      queryClient.setQueryData(["datasets", datasetId], updated)
      setName(null)
      setRenameError(null)
      setRenameMessage("Dataset name saved.")
      await queryClient.invalidateQueries({ queryKey: ["datasets", "list"] })
    },
  })
  const versionMutation = useMutation({
    mutationFn: (file: File) => uploadDatasetVersion(datasetId, file),
    onSuccess: async (result) => {
      setSelectedVersionId(result.version.id)
      setUploadError(null)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["datasets", datasetId] }),
        queryClient.invalidateQueries({ queryKey: ["datasets", "list"] }),
        queryClient.invalidateQueries({ queryKey: ["datasets", "limits"] }),
      ])
    },
  })
  const deletionMutation = useMutation({
    mutationFn: (impactToken: string) => deleteDataset(datasetId, impactToken),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["datasets", "list"] }),
        queryClient.invalidateQueries({ queryKey: ["datasets", "limits"] }),
        queryClient.invalidateQueries({ queryKey: ["training-jobs"] }),
        queryClient.invalidateQueries({ queryKey: ["models"] }),
      ])
      navigate("/datasets")
    },
    onError: (error) => {
      if (error instanceof DatasetDeletionError && error.impact) {
        queryClient.setQueryData(
          ["datasets", datasetId, "deletion-impact"],
          error.impact
        )
        setDeletionConfirmed(false)
      }
      setDeletionError(datasetErrorMessage(error))
    },
  })

  function openDeletionReview() {
    setDeletionConfirmed(false)
    setDeletionError(null)
    setDeletionOpen(true)
  }

  function closeDeletionReview() {
    if (deletionMutation.isPending) return
    setDeletionOpen(false)
    setDeletionConfirmed(false)
    setDeletionError(null)
  }

  async function confirmDeletion() {
    const impactToken = deletionImpactQuery.data?.impact_token
    if (
      !impactToken ||
      !deletionConfirmed ||
      deletionImpactQuery.data?.blockers.length
    ) {
      return
    }
    setDeletionError(null)
    try {
      await deletionMutation.mutateAsync(impactToken)
    } catch {
      // The mutation handler displays a safe message and refreshes stale impact data.
    }
  }

  async function saveName(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setRenameError(null)
    setRenameMessage(null)
    if (!displayName.trim()) {
      setRenameError("Dataset name cannot be empty.")
      return
    }
    try {
      await renameMutation.mutateAsync(displayName.trim())
    } catch (error) {
      setRenameError(datasetErrorMessage(error))
    }
  }

  async function handleVersionFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = ""
    setUploadError(null)
    if (!file) return
    const allowed = /\.(csv|xlsx|xls)$/i.test(file.name)
    if (!allowed) {
      setUploadError("Choose a CSV, XLSX, or XLS file.")
      return
    }
    const maxBytes = limitsQuery.data?.max_upload_bytes
    if (maxBytes !== undefined && file.size > maxBytes) {
      setUploadError(
        `This file exceeds the ${formatBytes(maxBytes)} upload limit.`
      )
      return
    }
    try {
      await versionMutation.mutateAsync(file)
    } catch (error) {
      setUploadError(datasetErrorMessage(error))
    }
  }

  if (datasetQuery.isPending) {
    return (
      <Card>
        <CardContent className="flex min-h-56 items-center justify-center gap-2 text-sm text-muted-foreground">
          <LoaderCircle className="size-4 animate-spin" /> Loading dataset…
        </CardContent>
      </Card>
    )
  }
  if (datasetQuery.isError || !datasetQuery.data) {
    return (
      <div className="space-y-4">
        <Button variant="ghost" asChild>
          <Link to="/datasets">
            <ArrowLeft /> Back to datasets
          </Link>
        </Button>
        <Card>
          <CardContent className="flex min-h-48 flex-col items-center justify-center gap-3 text-center">
            <p role="alert" className="text-sm text-destructive">
              {datasetErrorMessage(datasetQuery.error)}
            </p>
            <Button
              variant="outline"
              onClick={() => void datasetQuery.refetch()}
            >
              <RefreshCw /> Try again
            </Button>
          </CardContent>
        </Card>
      </div>
    )
  }

  const dataset = datasetQuery.data
  const profileColumns = selectedVersion
    ? getProfileColumns(selectedVersion)
    : []
  const maxUploadBytes = limitsQuery.data?.max_upload_bytes
  const storageRemaining = limitsQuery.data?.storage_remaining_bytes
  const hasActiveJobs = versions.some(
    (version) => version.status === "queued" || version.status === "processing"
  )

  return (
    <div className="space-y-7">
      <div className="space-y-3">
        <Button variant="ghost" size="sm" asChild className="-ml-2">
          <Link to="/datasets">
            <ArrowLeft /> Back to datasets
          </Link>
        </Button>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0 space-y-1">
            <p className="text-sm font-medium text-primary">Dataset details</p>
            <h2 className="truncate text-3xl font-semibold tracking-tight">
              {dataset.name}
            </h2>
            <p className="text-sm text-muted-foreground">
              Created {formatDate(dataset.created_at)} · {versions.length}{" "}
              immutable version{versions.length === 1 ? "" : "s"}
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {hasActiveJobs && (
              <Badge
                variant="outline"
                className="gap-1 border-blue-500/30 bg-blue-500/10 text-blue-700 dark:text-blue-300"
              >
                <LoaderCircle className="size-3 animate-spin" /> Processing
                updates
              </Badge>
            )}
            <Button
              variant="outline"
              onClick={() => void datasetQuery.refetch()}
            >
              <RefreshCw /> Refresh
            </Button>
            <Button variant="destructive" onClick={openDeletionReview}>
              <Trash2 /> Delete dataset
            </Button>
          </div>
        </div>
      </div>

      <section className="grid gap-4 xl:grid-cols-[minmax(0,1.2fr)_minmax(18rem,0.8fr)]">
        <Card>
          <CardHeader>
            <CardTitle>Dataset settings</CardTitle>
            <CardDescription>
              Change the display name without modifying existing files or
              versions.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(event) => void saveName(event)}
              className="flex flex-col gap-3 sm:flex-row sm:items-end"
            >
              <div className="min-w-0 flex-1 space-y-1.5">
                <label
                  htmlFor="dataset-display-name"
                  className="text-sm font-medium"
                >
                  Dataset name
                </label>
                <input
                  id="dataset-display-name"
                  value={displayName}
                  onChange={(event) => {
                    setName(event.target.value)
                    setRenameMessage(null)
                  }}
                  maxLength={255}
                  className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20"
                  required
                />
              </div>
              <Button
                type="submit"
                variant="outline"
                disabled={
                  renameMutation.isPending ||
                  displayName.trim() === dataset.name
                }
              >
                {renameMutation.isPending ? (
                  <LoaderCircle className="animate-spin" />
                ) : (
                  <Save />
                )}
                Save name
              </Button>
            </form>
            {renameMessage && (
              <p
                role="status"
                className="mt-3 text-sm text-emerald-700 dark:text-emerald-300"
              >
                {renameMessage}
              </p>
            )}
            {renameError && (
              <p role="alert" className="mt-3 text-sm text-destructive">
                {renameError}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Add a new version</CardTitle>
            <CardDescription>
              Upload a replacement without overwriting earlier versions.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <input
              ref={versionInputRef}
              type="file"
              accept=".csv,.xlsx,.xls"
              className="sr-only"
              aria-label="Choose a new dataset version"
              onChange={(event) => void handleVersionFile(event)}
            />
            <Button
              className="w-full"
              variant="outline"
              disabled={versionMutation.isPending || storageRemaining === 0}
              onClick={() => versionInputRef.current?.click()}
            >
              {versionMutation.isPending ? (
                <LoaderCircle className="animate-spin" />
              ) : (
                <UploadCloud />
              )}
              {versionMutation.isPending
                ? "Uploading version…"
                : "Choose file to upload"}
            </Button>
            <p className="text-xs text-muted-foreground">
              CSV, XLSX, or XLS
              {maxUploadBytes ? ` · up to ${formatBytes(maxUploadBytes)}` : ""}
            </p>
            {uploadError && (
              <p
                role="alert"
                className="rounded-lg border border-destructive/25 bg-destructive/5 px-3 py-2 text-sm text-destructive"
              >
                {uploadError}
              </p>
            )}
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-4 lg:grid-cols-[minmax(14rem,0.55fr)_minmax(0,1.45fr)]">
        <Card>
          <CardHeader>
            <CardTitle>Version history</CardTitle>
            <CardDescription>
              Each upload is retained as a separate version.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {versions.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No uploaded versions yet.
              </p>
            ) : (
              versions.map((version) => (
                <button
                  type="button"
                  key={version.id}
                  onClick={() => setSelectedVersionId(version.id)}
                  aria-pressed={selectedVersion?.id === version.id}
                  className={`w-full rounded-lg border p-3 text-left transition-colors ${selectedVersion?.id === version.id ? "border-primary/50 bg-primary/5" : "bg-background hover:bg-muted/50"}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold">
                      Version {version.version_number}
                    </span>
                    <VersionStatus status={version.status} />
                  </div>
                  <p className="mt-1 truncate text-xs text-muted-foreground">
                    {version.original_filename}
                  </p>
                  <p className="mt-1 text-[11px] text-muted-foreground">
                    {formatDate(version.created_at)}
                  </p>
                </button>
              ))
            )}
          </CardContent>
        </Card>

        <div className="space-y-4">
          {selectedVersion ? (
            <>
              <Card>
                <CardHeader>
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0">
                      <CardTitle>
                        Version {selectedVersion.version_number}
                      </CardTitle>
                      <CardDescription className="mt-1 truncate">
                        {selectedVersion.original_filename}
                      </CardDescription>
                    </div>
                    <VersionStatus status={selectedVersion.status} />
                  </div>
                </CardHeader>
                <CardContent>
                  <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                    {[
                      ["Rows", formatCount(selectedVersion.row_count)],
                      ["Columns", formatCount(selectedVersion.column_count)],
                      [
                        "Original file",
                        formatBytes(selectedVersion.raw_size_bytes),
                      ],
                      [
                        "Parquet snapshot",
                        selectedVersion.parquet_size_bytes
                          ? formatBytes(selectedVersion.parquet_size_bytes)
                          : "—",
                      ],
                    ].map(([label, value]) => (
                      <div key={label} className="rounded-lg bg-muted/40 p-3">
                        <p className="text-xs text-muted-foreground">{label}</p>
                        <p className="mt-1 text-base font-semibold tabular-nums">
                          {value}
                        </p>
                      </div>
                    ))}
                  </div>
                  <div className="mt-4 flex flex-wrap gap-x-5 gap-y-2 border-t pt-3 text-xs text-muted-foreground">
                    <span>
                      Format:{" "}
                      <strong className="font-medium text-foreground uppercase">
                        {selectedVersion.source_format}
                      </strong>
                    </span>
                    <span>
                      Uploaded: {formatDate(selectedVersion.created_at)}
                    </span>
                    {selectedVersion.completed_at && (
                      <span>
                        Completed: {formatDate(selectedVersion.completed_at)}
                      </span>
                    )}
                  </div>
                  {selectedVersion.status === "queued" && (
                    <div className="mt-4 flex items-center gap-2 rounded-lg bg-amber-500/10 px-3 py-2.5 text-sm text-amber-800 dark:text-amber-200">
                      <Clock3 className="size-4 shrink-0" /> Waiting for an
                      ingestion worker.
                    </div>
                  )}
                  {selectedVersion.status === "processing" && (
                    <div
                      role="status"
                      className="mt-4 flex items-center gap-2 rounded-lg bg-blue-500/10 px-3 py-2.5 text-sm text-blue-800 dark:text-blue-200"
                    >
                      <LoaderCircle className="size-4 animate-spin" />{" "}
                      Validating, profiling, and creating the Parquet snapshot…
                    </div>
                  )}
                  {selectedVersion.status === "failed" && (
                    <div
                      role="alert"
                      className="mt-4 rounded-lg border border-destructive/25 bg-destructive/5 px-3 py-2.5 text-sm text-destructive"
                    >
                      {failedVersionMessage(selectedVersion.error_code)}
                    </div>
                  )}
                  {selectedVersion.status === "ready" && (
                    <div
                      role="status"
                      className="mt-4 flex items-center gap-2 text-sm text-emerald-700 dark:text-emerald-300"
                    >
                      <CheckCircle2 className="size-4" /> Processing completed
                      successfully.
                    </div>
                  )}
                </CardContent>
              </Card>

              {selectedVersion.status === "ready" && (
                <DatasetExplorer
                  key={selectedVersion.id}
                  rowCount={selectedVersion.row_count}
                  columnCount={selectedVersion.column_count}
                  columns={profileColumns}
                />
              )}

              {selectedVersion.status === "ready" && (
                <Card>
                  <CardHeader>
                    <CardTitle>Data preview</CardTitle>
                    <CardDescription>
                      First rows from the processed Parquet snapshot. The
                      preview is limited to 20 rows, 50 columns, and 200
                      characters per text cell.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    {previewQuery.isPending ? (
                      <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
                        <LoaderCircle className="size-4 animate-spin" /> Loading
                        preview…
                      </div>
                    ) : previewQuery.isError ? (
                      <div className="space-y-3">
                        <p role="alert" className="text-sm text-destructive">
                          {datasetErrorMessage(previewQuery.error)}
                        </p>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => void previewQuery.refetch()}
                        >
                          <RefreshCw /> Retry preview
                        </Button>
                      </div>
                    ) : previewQuery.data ? (
                      <div className="space-y-3">
                        <div className="overflow-x-auto rounded-lg border">
                          <table className="w-full min-w-max text-left text-xs">
                            <thead className="bg-muted/50 text-muted-foreground">
                              <tr>
                                {previewQuery.data.columns.map((column) => (
                                  <th
                                    key={column}
                                    className="max-w-64 px-3 py-2.5 font-medium"
                                  >
                                    {column}
                                  </th>
                                ))}
                              </tr>
                            </thead>
                            <tbody className="divide-y">
                              {previewQuery.data.rows.map((row, rowIndex) => (
                                <tr
                                  key={rowIndex}
                                  className="odd:bg-background even:bg-muted/20"
                                >
                                  {previewQuery.data!.columns.map((column) => (
                                    <td
                                      key={column}
                                      className="max-w-64 truncate px-3 py-2 font-mono"
                                      title={formatCell(row[column] ?? null)}
                                    >
                                      {formatCell(row[column] ?? null)}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                        <p className="text-xs text-muted-foreground">
                          Showing {previewQuery.data.returned_rows} of{" "}
                          {new Intl.NumberFormat().format(
                            previewQuery.data.total_rows
                          )}{" "}
                          rows
                          {previewQuery.data.truncated
                            ? " · preview truncated"
                            : ""}
                          {previewQuery.data.columns_truncated
                            ? " · only the first 50 columns are shown"
                            : ""}
                          .
                        </p>
                      </div>
                    ) : null}
                  </CardContent>
                </Card>
              )}

              {selectedVersion.status === "ready" && (
                <Card>
                  <CardHeader>
                    <CardTitle>Column details</CardTitle>
                    <CardDescription>
                      Field-level type inference, null counts, distinct counts,
                      and representative values.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    {profileColumns.length === 0 ? (
                      <p className="text-sm text-muted-foreground">
                        No column profile is available for this version.
                      </p>
                    ) : (
                      <div className="space-y-3">
                        <div className="overflow-x-auto rounded-lg border">
                          <table className="w-full min-w-[44rem] text-left text-xs">
                            <thead className="bg-muted/50 text-muted-foreground">
                              <tr>
                                <th className="px-3 py-2.5 font-medium">
                                  Column
                                </th>
                                <th className="px-3 py-2.5 font-medium">
                                  Inferred type
                                </th>
                                <th className="px-3 py-2.5 text-right font-medium">
                                  Nulls
                                </th>
                                <th className="px-3 py-2.5 text-right font-medium">
                                  Distinct
                                </th>
                                <th className="px-3 py-2.5 font-medium">
                                  Example values
                                </th>
                              </tr>
                            </thead>
                            <tbody className="divide-y">
                              {profileColumns.slice(0, 30).map((column) => (
                                <tr key={column.name} className="align-top">
                                  <td
                                    className="max-w-48 truncate px-3 py-3 font-medium"
                                    title={column.name}
                                  >
                                    {column.name}
                                  </td>
                                  <td className="px-3 py-3">
                                    <Badge variant="secondary">
                                      {column.type}
                                    </Badge>
                                  </td>
                                  <td className="px-3 py-3 text-right tabular-nums">
                                    {new Intl.NumberFormat().format(
                                      column.null_count
                                    )}
                                  </td>
                                  <td className="px-3 py-3 text-right tabular-nums">
                                    {column.distinct_count === null
                                      ? `${new Intl.NumberFormat().format(column.distinct_count_lower_bound)}+`
                                      : new Intl.NumberFormat().format(
                                          column.distinct_count
                                        )}
                                  </td>
                                  <td className="max-w-80 px-3 py-3">
                                    <div className="flex flex-wrap gap-1">
                                      {column.examples
                                        .slice(0, 5)
                                        .map((example, index) => (
                                          <span
                                            key={`${column.name}-${index}`}
                                            className="max-w-36 truncate rounded bg-muted px-1.5 py-1 font-mono"
                                            title={example}
                                          >
                                            {example}
                                          </span>
                                        ))}
                                      {column.examples.length === 0 && (
                                        <span className="text-muted-foreground">
                                          No non-empty values
                                        </span>
                                      )}
                                    </div>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                        {profileColumns.length > 30 && (
                          <p className="text-xs text-muted-foreground">
                            Showing 30 of {profileColumns.length} columns to
                            keep this view responsive.
                          </p>
                        )}
                      </div>
                    )}
                  </CardContent>
                </Card>
              )}
            </>
          ) : (
            <Card>
              <CardContent className="flex min-h-48 items-center justify-center text-sm text-muted-foreground">
                Upload a file to create the first version.
              </CardContent>
            </Card>
          )}
        </div>
      </section>

      {deletionOpen && (
        <div
          className="fixed inset-0 z-50 grid place-items-center bg-black/55 p-4 backdrop-blur-[2px]"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) closeDeletionReview()
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="dataset-delete-title"
            aria-describedby="dataset-delete-description"
            className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-xl border bg-background p-5 shadow-2xl sm:p-6"
          >
            <div className="flex items-start gap-3">
              <div className="grid size-10 shrink-0 place-items-center rounded-lg bg-destructive/10 text-destructive">
                <ShieldAlert className="size-5" aria-hidden="true" />
              </div>
              <div className="min-w-0 flex-1">
                <h3 id="dataset-delete-title" className="text-lg font-semibold">
                  Review dataset deletion
                </h3>
                <p
                  id="dataset-delete-description"
                  className="mt-1 text-sm leading-6 text-muted-foreground"
                >
                  This action permanently removes{" "}
                  <strong className="text-foreground">
                    {typeof deletionImpactQuery.data?.dataset.name === "string"
                      ? deletionImpactQuery.data.dataset.name
                      : dataset.name}
                  </strong>
                  , every immutable version, every experiment and registered
                  model version derived from it, and their stored files. Logical
                  model entries may remain with no versions. Review the full
                  impact.
                </p>
              </div>
              <Button
                type="button"
                size="icon-sm"
                variant="ghost"
                aria-label="Close deletion review"
                disabled={deletionMutation.isPending}
                onClick={closeDeletionReview}
              >
                ×
              </Button>
            </div>

            {deletionImpactQuery.isPending ? (
              <div className="flex min-h-40 items-center justify-center gap-2 text-sm text-muted-foreground">
                <LoaderCircle className="size-4 animate-spin" /> Calculating
                deletion impact…
              </div>
            ) : deletionImpactQuery.isError || !deletionImpactQuery.data ? (
              <div className="mt-5 space-y-3 rounded-lg border p-4">
                <p role="alert" className="text-sm text-destructive">
                  {datasetErrorMessage(deletionImpactQuery.error)}
                </p>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => void deletionImpactQuery.refetch()}
                >
                  <RefreshCw /> Retry impact check
                </Button>
              </div>
            ) : (
              <div className="mt-5 space-y-4">
                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="rounded-lg border p-3">
                    <p className="text-xs text-muted-foreground">
                      Dataset versions
                    </p>
                    <p className="mt-1 text-xl font-semibold tabular-nums">
                      {deletionImpactQuery.data.versions.length}
                    </p>
                  </div>
                  <div className="rounded-lg border p-3">
                    <p className="text-xs text-muted-foreground">
                      Stored files
                    </p>
                    <p className="mt-1 text-xl font-semibold tabular-nums">
                      {deletionImpactQuery.data.total_file_count}
                    </p>
                  </div>
                  <div className="rounded-lg border p-3">
                    <p className="text-xs text-muted-foreground">
                      Storage to remove
                    </p>
                    <p className="mt-1 text-xl font-semibold tabular-nums">
                      {formatBytes(deletionImpactQuery.data.total_bytes)}
                    </p>
                  </div>
                </div>

                <div className="space-y-2">
                  <h4 className="text-sm font-semibold">Versions included</h4>
                  {deletionImpactQuery.data.versions.length ? (
                    <div className="overflow-x-auto rounded-lg border">
                      <table className="w-full min-w-[38rem] text-left text-xs">
                        <thead className="bg-muted/50 text-muted-foreground">
                          <tr>
                            <th className="px-3 py-2.5 font-medium">
                              Version / file
                            </th>
                            <th className="px-3 py-2.5 font-medium">
                              Processing
                            </th>
                            <th className="px-3 py-2.5 text-right font-medium">
                              Rows × columns
                            </th>
                            <th className="px-3 py-2.5 text-right font-medium">
                              Raw + snapshot
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y">
                          {deletionImpactQuery.data.versions.map((version) => (
                            <tr key={version.id}>
                              <td className="max-w-64 px-3 py-3">
                                <p className="font-medium">
                                  Version {version.version_number}
                                </p>
                                <p
                                  className="truncate text-muted-foreground"
                                  title={version.original_filename}
                                >
                                  {version.original_filename}
                                </p>
                              </td>
                              <td className="px-3 py-3 capitalize">
                                {version.job_status ?? version.status}
                              </td>
                              <td className="px-3 py-3 text-right tabular-nums">
                                {version.row_count === null
                                  ? "—"
                                  : new Intl.NumberFormat().format(
                                      version.row_count
                                    )}
                                {" × "}
                                {version.column_count === null
                                  ? "—"
                                  : new Intl.NumberFormat().format(
                                      version.column_count
                                    )}
                              </td>
                              <td className="px-3 py-3 text-right tabular-nums">
                                {formatBytes(version.raw_size_bytes)} +{" "}
                                {formatBytes(version.parquet_size_bytes ?? 0)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p className="rounded-lg border px-3 py-4 text-sm text-muted-foreground">
                      This dataset has no uploaded versions.
                    </p>
                  )}
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-2">
                    <h4 className="text-sm font-semibold">Files by type</h4>
                    {deletionImpactQuery.data.files_by_kind.map((file) => (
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
                  </div>
                  <div className="space-y-2">
                    <h4 className="text-sm font-semibold">Processing jobs</h4>
                    {Object.entries(deletionImpactQuery.data.jobs).map(
                      ([state, count]) => (
                        <div
                          key={state}
                          className="flex items-center justify-between gap-3 text-sm"
                        >
                          <span className="text-muted-foreground capitalize">
                            {state}
                          </span>
                          <span className="font-medium tabular-nums">
                            {count}
                          </span>
                        </div>
                      )
                    )}
                  </div>
                </div>

                {deletionImpactQuery.data.experiments.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-sm font-semibold">
                      Experiments included
                    </h4>
                    <div className="divide-y rounded-lg border">
                      {deletionImpactQuery.data.experiments.map(
                        (experiment) => (
                          <div
                            key={String(experiment.id)}
                            className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-sm"
                          >
                            <div>
                              <p className="font-medium">
                                {String(experiment.algorithm_id).replaceAll(
                                  "_",
                                  " "
                                )}
                              </p>
                              <p className="text-xs text-muted-foreground capitalize">
                                {String(experiment.task_type)} ·{" "}
                                {String(experiment.status)}
                              </p>
                            </div>
                            <span className="text-xs text-muted-foreground">
                              Will be deleted
                            </span>
                          </div>
                        )
                      )}
                    </div>
                  </div>
                )}

                {deletionImpactQuery.data.model_versions.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-sm font-semibold">
                      Registered model versions included
                    </h4>
                    <div className="divide-y rounded-lg border">
                      {deletionImpactQuery.data.model_versions.map(
                        (version) => (
                          <div
                            key={String(version.id)}
                            className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-sm"
                          >
                            <div>
                              <p className="font-medium">
                                {String(version.model_name)} · v
                                {String(version.version_number)}
                              </p>
                              <p className="text-xs text-muted-foreground capitalize">
                                {String(version.algorithm_id).replaceAll(
                                  "_",
                                  " "
                                )}{" "}
                                · {String(version.task_type)}
                              </p>
                            </div>
                            <span className="text-xs text-muted-foreground tabular-nums">
                              {formatBytes(
                                Number(version.artifact_size_bytes ?? 0) +
                                  Number(version.manifest_size_bytes ?? 0)
                              )}
                            </span>
                          </div>
                        )
                      )}
                    </div>
                  </div>
                )}

                {(deletionImpactQuery.data.deployments ?? []).length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-sm font-semibold">
                      Deployments that will be deleted
                    </h4>
                    <div className="divide-y rounded-lg border">
                      {(deletionImpactQuery.data.deployments ?? []).map(
                        (deployment) => (
                          <div
                            key={String(deployment.id)}
                            className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-sm"
                          >
                            <div>
                              <p className="font-medium">
                                {String(deployment.name)}
                              </p>
                              <p className="text-xs text-muted-foreground">
                                {String(deployment.model_name)} · v
                                {String(deployment.version_number)} ·{" "}
                                {String(deployment.status)}
                              </p>
                            </div>
                            <span className="text-xs text-muted-foreground">
                              Will be deleted
                            </span>
                          </div>
                        )
                      )}
                    </div>
                  </div>
                )}

                {deletionImpactQuery.data.models.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-sm font-semibold">
                      Logical models affected
                    </h4>
                    <div className="divide-y rounded-lg border">
                      {deletionImpactQuery.data.models.map((model) => (
                        <div
                          key={String(model.id)}
                          className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-sm"
                        >
                          <div>
                            <p className="font-medium">{String(model.name)}</p>
                            <p className="text-xs text-muted-foreground">
                              {String(model.versions_removed)} versions removed
                              · {String(model.versions_remaining)} remain
                            </p>
                          </div>
                          <span className="text-xs text-muted-foreground">
                            {model.will_be_empty === true
                              ? "Model remains empty"
                              : "Model remains with its other versions"}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {deletionImpactQuery.data.blockers.length > 0 && (
                  <div className="space-y-2 rounded-lg border border-amber-500/35 bg-amber-500/10 p-3">
                    <p className="text-sm font-semibold text-amber-900 dark:text-amber-200">
                      Deletion is blocked
                    </p>
                    {deletionImpactQuery.data.blockers.map((blocker) => (
                      <p
                        key={String(blocker.code)}
                        className="text-sm text-amber-900 dark:text-amber-100"
                      >
                        {String(blocker.message)}
                      </p>
                    ))}
                  </div>
                )}

                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={deletionImpactQuery.isFetching}
                  onClick={() => {
                    setDeletionError(null)
                    setDeletionConfirmed(false)
                    void deletionImpactQuery.refetch()
                  }}
                >
                  {deletionImpactQuery.isFetching ? (
                    <LoaderCircle className="size-3.5 animate-spin" />
                  ) : (
                    <RefreshCw />
                  )}
                  Refresh impact
                </Button>

                <p className="text-xs text-muted-foreground">
                  This confirmation expires{" "}
                  {formatDate(deletionImpactQuery.data.expires_at)}. A changed
                  dataset requires a new impact review.
                </p>

                {deletionError && (
                  <p
                    role="alert"
                    className="rounded-lg border border-destructive/25 bg-destructive/5 px-3 py-2 text-sm text-destructive"
                  >
                    {deletionError}
                  </p>
                )}

                {deletionImpactQuery.data.blockers.length === 0 && (
                  <label className="flex items-start gap-2 rounded-lg border p-3 text-sm">
                    <input
                      type="checkbox"
                      checked={deletionConfirmed}
                      onChange={(event) =>
                        setDeletionConfirmed(event.target.checked)
                      }
                      className="mt-0.5 size-4 accent-destructive"
                    />
                    <span>
                      I understand this permanently deletes this dataset, its
                      experiments, registered versions and listed stored files.
                    </span>
                  </label>
                )}
              </div>
            )}

            <div className="mt-6 flex flex-col-reverse justify-end gap-2 border-t pt-4 sm:flex-row">
              <Button
                type="button"
                variant="outline"
                disabled={deletionMutation.isPending}
                onClick={closeDeletionReview}
              >
                Cancel
              </Button>
              <Button
                type="button"
                variant="destructive"
                disabled={
                  !deletionImpactQuery.data ||
                  deletionImpactQuery.isError ||
                  deletionImpactQuery.isPending ||
                  deletionImpactQuery.isFetching ||
                  deletionImpactQuery.data.blockers.length > 0 ||
                  !deletionConfirmed ||
                  deletionMutation.isPending
                }
                onClick={() => void confirmDeletion()}
              >
                {deletionMutation.isPending ? (
                  <LoaderCircle className="size-4 animate-spin" />
                ) : (
                  <Trash2 />
                )}
                Permanently delete dataset
              </Button>
            </div>
          </section>
        </div>
      )}
    </div>
  )
}
