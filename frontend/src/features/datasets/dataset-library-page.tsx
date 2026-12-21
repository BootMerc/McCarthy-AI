import {
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
} from "react"
import {
  ArrowLeft,
  ArrowRight,
  Database,
  FileSpreadsheet,
  FileUp,
  LoaderCircle,
  RefreshCw,
  UploadCloud,
} from "lucide-react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "react-router"

import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  createDataset,
  datasetErrorMessage,
  formatBytes,
  formatDate,
  getDatasetLimits,
  listDatasets,
} from "@/features/datasets/datasets-api"

const PAGE_SIZE = 25
const ACCEPTED_EXTENSIONS = [".csv", ".xlsx", ".xls"]

function isSupportedFile(file: File) {
  const name = file.name.toLowerCase()
  return ACCEPTED_EXTENSIONS.some((extension) => name.endsWith(extension))
}

export function DatasetLibraryPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [name, setName] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [offset, setOffset] = useState(0)

  const datasetsQuery = useQuery({
    queryKey: ["datasets", "list", offset],
    queryFn: () => listDatasets(PAGE_SIZE, offset),
  })
  const limitsQuery = useQuery({
    queryKey: ["datasets", "limits"],
    queryFn: getDatasetLimits,
  })
  const uploadMutation = useMutation({
    mutationFn: () => createDataset(name.trim(), file as File),
    onSuccess: async (result) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["datasets", "list"] }),
        queryClient.invalidateQueries({ queryKey: ["datasets", "limits"] }),
      ])
      navigate(`/datasets/${result.dataset.id}`)
    },
  })

  const limits = limitsQuery.data
  const page = datasetsQuery.data
  const storagePercent = limits
    ? Math.min(
        100,
        (limits.storage_used_bytes / limits.storage_quota_bytes) * 100
      )
    : 0

  function selectFile(candidate: File | undefined) {
    setFileError(null)
    setUploadError(null)
    if (!candidate) {
      setFile(null)
      return
    }
    if (!isSupportedFile(candidate)) {
      setFile(null)
      setFileError("Choose a CSV, XLSX, or XLS file.")
      return
    }
    if (limits && candidate.size > limits.max_upload_bytes) {
      setFile(null)
      setFileError(
        `This file exceeds the ${formatBytes(limits.max_upload_bytes)} upload limit.`
      )
      return
    }
    setFile(candidate)
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    selectFile(event.target.files?.[0])
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setIsDragging(false)
    selectFile(event.dataTransfer.files?.[0])
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setUploadError(null)
    if (!name.trim()) {
      setUploadError("Enter a name for this dataset.")
      return
    }
    if (!file) {
      setUploadError("Choose a dataset file to upload.")
      return
    }
    try {
      await uploadMutation.mutateAsync()
    } catch (error) {
      setUploadError(datasetErrorMessage(error))
    }
  }

  return (
    <div className="space-y-7">
      <section className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <p className="text-sm font-medium text-primary">Data workspace</p>
          <h2
            title="Upload, inspect, and manage the datasets used in your experiments."
            className="text-3xl font-semibold tracking-tight"
          >
            Datasets
          </h2>
          <p className="max-w-2xl text-sm leading-6 text-muted-foreground">
            Upload CSV and Excel files, track processing, and inspect the column
            profiles that will feed your experiments.
          </p>
        </div>
      </section>

      <section className="grid gap-4 xl:grid-cols-[minmax(0,1.5fr)_minmax(18rem,0.8fr)]">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <div className="grid size-9 place-items-center rounded-lg bg-muted text-muted-foreground">
                <UploadCloud className="size-4" aria-hidden="true" />
              </div>
              <div>
                <CardTitle>Upload a dataset</CardTitle>
                <CardDescription>
                  Start a new dataset with an immutable first version.
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(event) => void handleUpload(event)}
              className="space-y-4"
            >
              <div className="space-y-1.5">
                <label
                  htmlFor="new-dataset-name"
                  className="text-sm font-medium"
                >
                  Dataset name
                </label>
                <input
                  id="new-dataset-name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  maxLength={255}
                  placeholder="e.g. Q4 sales data"
                  className="h-10 w-full rounded-lg border bg-background px-3 text-sm transition outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20"
                  required
                />
              </div>

              <input
                ref={fileInputRef}
                id="dataset-file"
                type="file"
                accept=".csv,.xlsx,.xls"
                onChange={handleFileChange}
                className="sr-only"
                aria-label="Choose a dataset file"
              />
              <div
                onDragOver={(event) => {
                  event.preventDefault()
                  setIsDragging(true)
                }}
                onDragLeave={(event) => {
                  if (
                    !event.currentTarget.contains(
                      event.relatedTarget as Node | null
                    )
                  )
                    setIsDragging(false)
                }}
                onDrop={handleDrop}
                className={`rounded-xl border border-dashed p-6 text-center transition-colors ${isDragging ? "border-primary bg-primary/5" : "border-border bg-muted/20"}`}
              >
                <div className="mx-auto grid size-11 place-items-center rounded-xl bg-background text-muted-foreground shadow-sm">
                  <FileSpreadsheet className="size-5" aria-hidden="true" />
                </div>
                {file ? (
                  <div className="mt-3 space-y-1">
                    <p className="text-sm font-medium">{file.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {formatBytes(file.size)}
                    </p>
                    <button
                      type="button"
                      onClick={() => {
                        setFile(null)
                        if (fileInputRef.current)
                          fileInputRef.current.value = ""
                      }}
                      className="mt-1 text-xs font-medium text-primary hover:underline"
                    >
                      Remove file
                    </button>
                  </div>
                ) : (
                  <div className="mt-3 space-y-1">
                    <p className="text-sm font-medium">
                      Drop your file here, or{" "}
                      <button
                        type="button"
                        onClick={() => fileInputRef.current?.click()}
                        className="text-primary underline underline-offset-4"
                      >
                        browse files
                      </button>
                    </p>
                    <p className="text-xs text-muted-foreground">
                      CSV, XLSX, or XLS ·{" "}
                      {limits
                        ? `up to ${formatBytes(limits.max_upload_bytes)}`
                        : "checking upload limit…"}
                    </p>
                  </div>
                )}
              </div>

              {fileError && (
                <p role="alert" className="text-sm text-destructive">
                  {fileError}
                </p>
              )}
              {uploadError && (
                <p
                  role="alert"
                  className="rounded-lg border border-destructive/25 bg-destructive/5 px-3 py-2.5 text-sm text-destructive"
                >
                  {uploadError}
                </p>
              )}

              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-xs leading-5 text-muted-foreground">
                  Files are validated and processed in the background. Original
                  uploads are kept as separate versions.
                </p>
                <Button
                  type="submit"
                  disabled={
                    uploadMutation.isPending ||
                    !limits ||
                    limits.storage_remaining_bytes <= 0
                  }
                >
                  {uploadMutation.isPending ? (
                    <LoaderCircle className="animate-spin" />
                  ) : (
                    <FileUp />
                  )}
                  {uploadMutation.isPending ? "Uploading…" : "Upload dataset"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Storage</CardTitle>
            <CardDescription>
              Your personal dataset storage quota.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {limitsQuery.isPending ? (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <LoaderCircle className="size-4 animate-spin" /> Loading storage
                limits…
              </div>
            ) : limitsQuery.isError ? (
              <div className="space-y-3">
                <p role="alert" className="text-sm text-destructive">
                  {datasetErrorMessage(limitsQuery.error)}
                </p>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => void limitsQuery.refetch()}
                >
                  <RefreshCw /> Retry
                </Button>
              </div>
            ) : limits ? (
              <div className="space-y-4">
                <div>
                  <div className="flex items-baseline justify-between gap-3">
                    <p className="text-2xl font-semibold tabular-nums">
                      {formatBytes(limits.storage_used_bytes)}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      of {formatBytes(limits.storage_quota_bytes)}
                    </p>
                  </div>
                  <div
                    className="mt-3 h-2 overflow-hidden rounded-full bg-muted"
                    role="progressbar"
                    aria-label="Storage used"
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={Math.round(storagePercent)}
                  >
                    <div
                      className="h-full rounded-full bg-primary transition-[width]"
                      style={{ width: `${storagePercent}%` }}
                    />
                  </div>
                </div>
                <div className="flex justify-between border-t pt-3 text-sm">
                  <span className="text-muted-foreground">Available</span>
                  <span className="font-medium tabular-nums">
                    {formatBytes(limits.storage_remaining_bytes)}
                  </span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-muted-foreground">
                    Maximum rows per dataset
                  </span>
                  <span className="font-medium tabular-nums">
                    {new Intl.NumberFormat().format(limits.max_dataset_rows)}
                  </span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-muted-foreground">Maximum columns</span>
                  <span className="font-medium tabular-nums">
                    {new Intl.NumberFormat().format(limits.max_dataset_columns)}
                  </span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-muted-foreground">
                    Queued processing limit
                  </span>
                  <span className="font-medium tabular-nums">
                    {limits.max_queued_ingest_jobs}
                  </span>
                </div>
              </div>
            ) : null}
          </CardContent>
        </Card>
      </section>

      <section className="space-y-4">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h3 className="text-lg font-semibold">Your dataset library</h3>
            <p className="text-sm text-muted-foreground">
              Your latest uploads and immutable dataset versions.
            </p>
          </div>
          {page && (
            <p className="text-xs text-muted-foreground">
              {new Intl.NumberFormat().format(page.total)} dataset
              {page.total === 1 ? "" : "s"}
            </p>
          )}
        </div>

        {datasetsQuery.isPending ? (
          <Card>
            <CardContent className="flex min-h-40 items-center justify-center gap-2 text-sm text-muted-foreground">
              <LoaderCircle className="size-4 animate-spin" /> Loading your
              datasets…
            </CardContent>
          </Card>
        ) : datasetsQuery.isError ? (
          <Card>
            <CardContent className="flex min-h-40 flex-col items-center justify-center gap-3 text-center">
              <p role="alert" className="text-sm text-destructive">
                {datasetErrorMessage(datasetsQuery.error)}
              </p>
              <Button
                variant="outline"
                onClick={() => void datasetsQuery.refetch()}
              >
                <RefreshCw /> Try again
              </Button>
            </CardContent>
          </Card>
        ) : page && page.items.length === 0 ? (
          <Card>
            <CardContent className="flex min-h-52 flex-col items-center justify-center px-6 text-center">
              <div className="grid size-12 place-items-center rounded-xl bg-muted text-muted-foreground">
                <Database className="size-5" aria-hidden="true" />
              </div>
              <h4 className="mt-4 font-semibold">No datasets yet</h4>
              <p className="mt-1 max-w-md text-sm leading-6 text-muted-foreground">
                Upload your first CSV or Excel file to start building your
                machine-learning workflow.
              </p>
            </CardContent>
          </Card>
        ) : page ? (
          <Card className="gap-0 py-0">
            <div className="hidden grid-cols-[minmax(12rem,1.5fr)_0.7fr_0.7fr_1fr_auto] gap-4 border-b bg-muted/30 px-5 py-3 text-xs font-medium text-muted-foreground md:grid">
              <span>Dataset</span>
              <span>Versions</span>
              <span>Latest version</span>
              <span>Last updated</span>
              <span />
            </div>
            <div className="divide-y">
              {page.items.map((dataset) => (
                <div
                  key={dataset.id}
                  className="grid gap-3 px-5 py-4 md:grid-cols-[minmax(12rem,1.5fr)_0.7fr_0.7fr_1fr_auto] md:items-center md:gap-4"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <div className="grid size-9 shrink-0 place-items-center rounded-lg bg-muted text-muted-foreground">
                      <Database className="size-4" aria-hidden="true" />
                    </div>
                    <div className="min-w-0">
                      <p className="truncate font-medium">{dataset.name}</p>
                      <p className="truncate text-xs text-muted-foreground">
                        Created {formatDate(dataset.created_at)}
                      </p>
                    </div>
                  </div>
                  <p className="text-sm md:text-muted-foreground">
                    <span className="mr-2 text-xs text-muted-foreground md:hidden">
                      Versions
                    </span>
                    {dataset.version_count}
                  </p>
                  <p className="text-sm md:text-muted-foreground">
                    <span className="mr-2 text-xs text-muted-foreground md:hidden">
                      Latest
                    </span>
                    {dataset.latest_version_number
                      ? `v${dataset.latest_version_number}`
                      : "—"}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    <span className="mr-2 text-xs md:hidden">Updated</span>
                    {formatDate(dataset.updated_at)}
                  </p>
                  <div className="md:justify-self-end">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => navigate(`/datasets/${dataset.id}`)}
                    >
                      View <ArrowRight />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
            {page.total > PAGE_SIZE && (
              <div className="flex items-center justify-between border-t px-5 py-3">
                <p className="text-xs text-muted-foreground">
                  Showing {offset + 1}–
                  {Math.min(offset + page.items.length, page.total)} of{" "}
                  {page.total}
                </p>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                  >
                    <ArrowLeft /> Previous
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={offset + PAGE_SIZE >= page.total}
                    onClick={() => setOffset(offset + PAGE_SIZE)}
                  >
                    Next <ArrowRight />
                  </Button>
                </div>
              </div>
            )}
          </Card>
        ) : null}
      </section>
    </div>
  )
}
