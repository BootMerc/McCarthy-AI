import type { ReactNode } from "react"
import { ArrowLeft, Cpu, Database, RefreshCw, ShieldCheck } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import type { ExperimentPreview } from "@/features/datasets/datasets-api"

type MatrixFormat = "auto" | "dense" | "sparse"

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  const units = ["KiB", "MiB", "GiB", "TiB"]
  let value = bytes / 1024
  let unit = units[0]
  for (let index = 0; value >= 1024 && index < units.length - 1; index += 1) {
    value /= 1024
    unit = units[index + 1]
  }
  return `${new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value)} ${unit}`
}

function formatCount(value: number) {
  return new Intl.NumberFormat().format(value)
}

export function ExperimentPreviewStep({
  matrixFormat,
  onMatrixFormatChange,
  preview,
  loading,
  error,
  onGenerate,
  onBack,
}: {
  matrixFormat: MatrixFormat
  onMatrixFormatChange: (value: MatrixFormat) => void
  preview: ExperimentPreview | undefined
  loading: boolean
  error: string | null
  onGenerate: () => void
  onBack: () => void
}) {
  const memory = preview?.memory_estimate
  const splitRows = preview?.split_rows
  const matrixShape = preview?.matrix_shape

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="grid size-9 place-items-center rounded-lg bg-primary/10 text-primary">
              <Cpu className="size-4" aria-hidden="true" />
            </div>
            <div className="space-y-1">
              <CardTitle>Preprocessing preview</CardTitle>
              <CardDescription>
                Prepare a reproducible split, fit transformations on training
                rows only, and estimate memory before building the matrices.
              </CardDescription>
            </div>
            <Badge variant="outline" className="ml-auto shrink-0">
              Preview only
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="space-y-2">
            <label
              htmlFor="experiment-matrix-format"
              className="text-sm font-medium"
            >
              Matrix format
            </label>
            <select
              id="experiment-matrix-format"
              value={matrixFormat}
              onChange={(event) =>
                onMatrixFormatChange(event.target.value as MatrixFormat)
              }
              disabled={loading}
              className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20 disabled:opacity-60"
            >
              <option value="auto">
                Automatic — prefer dense when it fits
              </option>
              <option value="dense">Dense</option>
              <option value="sparse">Sparse — requires one-hot encoding</option>
            </select>
            <p className="text-xs leading-5 text-muted-foreground">
              Estimates use training-split category counts and the configured
              safety factor. Algorithm-specific sparse compatibility is checked
              when an algorithm is selected.
            </p>
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive"
            >
              {error}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t pt-4">
            <Button type="button" variant="outline" onClick={onBack}>
              <ArrowLeft aria-hidden="true" /> Back to review
            </Button>
            <Button type="button" onClick={onGenerate} disabled={loading}>
              {loading ? (
                <>
                  <RefreshCw className="animate-spin" aria-hidden="true" />
                  Preparing preview
                </>
              ) : preview ? (
                <>
                  <RefreshCw aria-hidden="true" /> Rebuild preview
                </>
              ) : (
                "Build preprocessing preview"
              )}
            </Button>
          </div>
        </CardContent>
      </Card>

      {preview && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Usable rows"
              value={formatCount(preview.usable_rows)}
              detail={`${formatCount(preview.dataset_rows)} source rows`}
            />
            <MetricCard
              label="Training rows"
              value={formatCount(splitRows?.train ?? 0)}
              detail={`${formatCount(splitRows?.validation ?? 0)} validation · ${formatCount(splitRows?.test ?? 0)} test`}
            />
            <MetricCard
              label="Generated features"
              value={formatCount(preview.generated_feature_count)}
              detail={`${formatCount(preview.feature_names.length)} preview columns`}
            />
            <MetricCard
              label="Selected format"
              value={preview.matrix_format}
              detail={formatBytes(memory?.selected_bytes ?? 0)}
            />
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Database className="size-4" aria-hidden="true" />
                Dataset-level cleaning and split
              </CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <CountItem
                label="Duplicate rows removed"
                value={preview.duplicate_rows_removed}
              />
              <CountItem
                label="Missing target rows removed"
                value={preview.target_rows_removed}
              />
              <CountItem
                label="Drop-rows removals"
                value={preview.drop_rows_removed}
              />
              <CountItem
                label="Rows after cleaning"
                value={preview.usable_rows}
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Memory estimate</CardTitle>
              <CardDescription>
                Conservative estimate for the training matrix, including a
                {` ${memory?.safety_factor ?? 0}× `}safety factor. Budget:{" "}
                {formatBytes(memory?.budget_bytes ?? 0)}.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 sm:grid-cols-3">
              <MemoryItem
                label="Dense estimate"
                bytes={memory?.dense_bytes ?? 0}
                selected={preview.matrix_format === "dense"}
              />
              <MemoryItem
                label="Sparse estimate"
                bytes={memory?.sparse_bytes ?? 0}
                selected={preview.matrix_format === "sparse"}
              />
              <MemoryItem
                label="Configured budget"
                bytes={memory?.budget_bytes ?? 0}
                selected={false}
              />
            </CardContent>
          </Card>

          {preview.unseen_categories.length > 0 && (
            <NoticeCard title="Unseen held-out categories">
              {preview.unseen_categories.map((item, index) => (
                <p key={`${item.column}-${item.partition}-${index}`}>
                  <strong>{item.column}</strong>: {formatCount(item.count)}{" "}
                  unseen values in {item.partition}. One-hot encoding ignores
                  unseen categories. Ordinal features require an explicit
                  category order that includes every observed value.
                </p>
              ))}
            </NoticeCard>
          )}

          {preview.leakage_warnings.length > 0 && (
            <NoticeCard title="Training-split warnings">
              {preview.leakage_warnings.map((warning, index) => (
                <p key={`${warning.code}-${warning.column}-${index}`}>
                  {warning.column ? <strong>{warning.column}: </strong> : null}
                  {warning.message}
                </p>
              ))}
            </NoticeCard>
          )}

          <Card>
            <CardHeader>
              <CardTitle className="text-base">
                Prepared training preview
              </CardTitle>
              <CardDescription>
                {matrixShape?.train?.[0] ?? 0} training rows ×{" "}
                {matrixShape?.train?.[1] ?? 0} transformed columns. Showing at
                most {preview.training_preview.length} rows.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="max-w-full overflow-x-auto rounded-lg border">
                <table className="w-full min-w-max text-left text-xs">
                  <thead className="bg-muted/60">
                    <tr>
                      {preview.feature_names.map((name) => (
                        <th
                          key={name}
                          className="px-3 py-2 font-medium whitespace-nowrap"
                        >
                          {name}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {preview.training_preview.map((row, rowIndex) => (
                      <tr key={rowIndex}>
                        {row.map((value, columnIndex) => (
                          <td
                            key={`${rowIndex}-${columnIndex}`}
                            className="px-3 py-2 whitespace-nowrap tabular-nums"
                          >
                            {value === null ? "—" : String(value)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          <div className="flex items-start gap-2 rounded-lg border border-dashed bg-muted/30 p-3 text-xs leading-5 text-muted-foreground">
            <ShieldCheck
              className="mt-0.5 size-4 shrink-0"
              aria-hidden="true"
            />
            The transformer was fitted on training rows and reused for
            validation/test. No estimator was fitted, no experiment was saved,
            and no training job was queued.
          </div>
        </>
      )}
    </div>
  )
}

function MetricCard({
  label,
  value,
  detail,
}: {
  label: string
  value: string
  detail: string
}) {
  return (
    <Card>
      <CardContent className="space-y-1 p-4">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="text-xl font-semibold capitalize tabular-nums">{value}</p>
        <p className="text-xs text-muted-foreground">{detail}</p>
      </CardContent>
    </Card>
  )
}

function CountItem({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg bg-muted/40 p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 text-lg font-semibold tabular-nums">
        {formatCount(value)}
      </p>
    </div>
  )
}

function MemoryItem({
  label,
  bytes,
  selected,
}: {
  label: string
  bytes: number
  selected: boolean
}) {
  return (
    <div
      className={`rounded-lg border p-3 ${selected ? "border-primary/50 bg-primary/5" : "bg-muted/30"}`}
    >
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 text-lg font-semibold tabular-nums">
        {formatBytes(bytes)}
      </p>
      {selected ? (
        <Badge variant="outline" className="mt-2">
          Selected
        </Badge>
      ) : null}
    </div>
  )
}

function NoticeCard({
  title,
  children,
}: {
  title: string
  children: ReactNode
}) {
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base">{title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2 text-sm leading-6">
        {children}
      </CardContent>
    </Card>
  )
}
