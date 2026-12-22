import { useState } from "react"
import { Activity, Database, Hash, Rows3 } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import type { DatasetColumnProfile } from "@/features/datasets/datasets-api"

type DatasetProfileSummary = {
  missingCells: number
  missingPercent: number | null
  numericColumns: number
  typeCounts: { label: string; count: number }[]
}

type MissingColumn = {
  name: string
  nullCount: number
  percent: number | null
}

const numberFormat = new Intl.NumberFormat()
const percentFormat = new Intl.NumberFormat(undefined, {
  maximumFractionDigits: 1,
})

function formatProfileValue(value: string | number | undefined) {
  if (value === undefined) return "—"
  return typeof value === "number" ? numberFormat.format(value) : value
}

function isNumericType(type: string) {
  return type === "integer" || type === "float"
}

export function summarizeDatasetProfile(
  rowCount: number | null,
  columns: DatasetColumnProfile[]
): DatasetProfileSummary {
  const groups = [
    { label: "Numeric", count: 0 },
    { label: "Categorical", count: 0 },
    { label: "Date and time", count: 0 },
    { label: "Other", count: 0 },
  ]

  for (const column of columns) {
    const group = isNumericType(column.type)
      ? groups[0]
      : column.type === "string" || column.type === "boolean"
        ? groups[1]
        : column.type === "date" || column.type === "datetime"
          ? groups[2]
          : groups[3]
    group.count += 1
  }

  const missingCells = columns.reduce(
    (total, column) => total + Math.max(0, column.null_count),
    0
  )
  const possibleCells = (rowCount ?? 0) * columns.length

  return {
    missingCells,
    missingPercent:
      possibleCells > 0 ? (missingCells / possibleCells) * 100 : null,
    numericColumns: groups[0].count,
    typeCounts: groups.filter((group) => group.count > 0),
  }
}

export function getMissingValueColumns(
  rowCount: number | null,
  columns: DatasetColumnProfile[]
): MissingColumn[] {
  return columns
    .filter((column) => column.null_count > 0)
    .map((column) => ({
      name: column.name,
      nullCount: column.null_count,
      percent:
        rowCount !== null && rowCount > 0
          ? Math.min(100, (column.null_count / rowCount) * 100)
          : null,
    }))
    .sort((left, right) => (right.percent ?? -1) - (left.percent ?? -1))
    .slice(0, 6)
}

function MetricCard({
  label,
  value,
  detail,
  icon: Icon,
}: {
  label: string
  value: string
  detail: string
  icon: typeof Database
}) {
  return (
    <Card size="sm">
      <CardContent className="flex items-start justify-between gap-3 pt-3">
        <div className="min-w-0">
          <p className="text-xs font-medium text-muted-foreground">{label}</p>
          <p className="mt-1 text-2xl font-semibold tracking-tight tabular-nums">
            {value}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">{detail}</p>
        </div>
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-muted text-muted-foreground">
          <Icon className="size-4" aria-hidden="true" />
        </span>
      </CardContent>
    </Card>
  )
}

function ColumnTypeCard({
  typeCounts,
  totalColumns,
}: {
  typeCounts: DatasetProfileSummary["typeCounts"]
  totalColumns: number
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Column composition</CardTitle>
        <CardDescription>
          How the inferred fields are grouped by data type.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {totalColumns === 0 ? (
          <p className="text-sm text-muted-foreground">
            No column metadata is available.
          </p>
        ) : (
          <>
            <div
              role="img"
              aria-label={`Column composition: ${typeCounts.map((item) => `${item.count} ${item.label.toLowerCase()}`).join(", ")}`}
              className="flex h-3 overflow-hidden rounded-full bg-muted"
            >
              {typeCounts.map((item) => (
                <span
                  key={item.label}
                  className={
                    item.label === "Numeric"
                      ? "bg-sky-500"
                      : item.label === "Categorical"
                        ? "bg-violet-500"
                        : item.label === "Date and time"
                          ? "bg-emerald-500"
                          : "bg-muted-foreground"
                  }
                  style={{ width: `${(item.count / totalColumns) * 100}%` }}
                />
              ))}
            </div>
            <div className="grid grid-cols-2 gap-x-4 gap-y-3">
              {typeCounts.map((item) => (
                <div key={item.label} className="flex items-center gap-2">
                  <span
                    aria-hidden="true"
                    className={`size-2.5 shrink-0 rounded-sm ${
                      item.label === "Numeric"
                        ? "bg-sky-500"
                        : item.label === "Categorical"
                          ? "bg-violet-500"
                          : item.label === "Date and time"
                            ? "bg-emerald-500"
                            : "bg-muted-foreground"
                    }`}
                  />
                  <span className="min-w-0 flex-1 text-xs text-muted-foreground">
                    {item.label}
                  </span>
                  <span className="text-sm font-semibold tabular-nums">
                    {numberFormat.format(item.count)}
                  </span>
                </div>
              ))}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}

function MissingValuesCard({
  rowCount,
  columns,
}: {
  rowCount: number | null
  columns: DatasetColumnProfile[]
}) {
  const missingColumns = getMissingValueColumns(rowCount, columns)
  const affectedColumnCount = columns.filter(
    (column) => column.null_count > 0
  ).length

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between gap-2">
          <CardTitle>Missing values</CardTitle>
          <Badge variant="secondary">
            {numberFormat.format(affectedColumnCount)} affected
          </Badge>
        </div>
        <CardDescription>
          Share of rows with a missing value, for the most affected columns.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {columns.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No missing-value profile is available for this version.
          </p>
        ) : missingColumns.length === 0 ? (
          <div className="flex min-h-28 flex-col justify-center gap-1 rounded-lg border border-dashed p-4">
            <p className="text-sm font-medium">No missing values detected</p>
            <p className="text-xs text-muted-foreground">
              Every profiled column has a value in each ingested row.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {missingColumns.map((column) => (
              <div key={column.name} className="space-y-1.5">
                <div className="flex items-center justify-between gap-3 text-xs">
                  <span
                    className="min-w-0 truncate font-medium"
                    title={column.name}
                  >
                    {column.name}
                  </span>
                  <span className="shrink-0 text-muted-foreground tabular-nums">
                    {column.percent === null
                      ? `${numberFormat.format(column.nullCount)} missing`
                      : `${percentFormat.format(column.percent)}% · ${numberFormat.format(column.nullCount)}`}
                  </span>
                </div>
                <div
                  role="progressbar"
                  aria-label={`${column.name} missing values`}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={Number((column.percent ?? 0).toFixed(1))}
                  aria-valuetext={
                    column.percent === null
                      ? `${numberFormat.format(column.nullCount)} missing values; percentage unavailable`
                      : `${percentFormat.format(column.percent)} percent missing`
                  }
                  className="h-2 overflow-hidden rounded-full bg-muted"
                >
                  <div
                    className="h-full rounded-full bg-amber-500"
                    style={{ width: `${column.percent ?? 0}%` }}
                  />
                </div>
              </div>
            ))}
            {affectedColumnCount > missingColumns.length && (
              <p className="border-t pt-3 text-xs text-muted-foreground">
                Showing the {missingColumns.length} most affected of{" "}
                {affectedColumnCount} columns.
              </p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function CategoricalValuesCard({
  columns,
}: {
  columns: DatasetColumnProfile[]
}) {
  const categoricalColumns = columns.filter(
    (column) => column.type === "string" && (column.top_values?.length ?? 0) > 0
  )
  const [selectedColumnName, setSelectedColumnName] = useState<string | null>(
    null
  )
  const selectedColumn =
    categoricalColumns.find((column) => column.name === selectedColumnName) ??
    categoricalColumns[0]
  const values = selectedColumn?.top_values ?? []
  const maxCount = Math.max(1, ...values.map((item) => item.count))

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
          <div className="space-y-1">
            <CardTitle>Frequent categorical values</CardTitle>
            <CardDescription>
              Most common recorded values for a selected text column.
            </CardDescription>
          </div>
          {categoricalColumns.length > 1 && (
            <label className="sr-only" htmlFor="profile-category-column">
              Choose categorical column
            </label>
          )}
          {categoricalColumns.length > 1 && (
            <select
              id="profile-category-column"
              aria-label="Choose categorical column"
              value={selectedColumn?.name ?? ""}
              onChange={(event) => setSelectedColumnName(event.target.value)}
              className="h-9 max-w-full rounded-md border bg-background px-2 text-xs"
            >
              {categoricalColumns.map((column) => (
                <option key={column.name} value={column.name}>
                  {column.name}
                </option>
              ))}
            </select>
          )}
        </div>
      </CardHeader>
      <CardContent>
        {!selectedColumn ? (
          <div className="flex min-h-28 flex-col justify-center gap-1 rounded-lg border border-dashed p-4">
            <p className="text-sm font-medium">
              No categorical frequency profile
            </p>
            <p className="text-xs text-muted-foreground">
              This dataset has no text columns with recorded frequent values.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {values.slice(0, 8).map((item) => (
              <div
                key={item.value}
                className="grid grid-cols-[minmax(0,1fr)_3fr_auto] items-center gap-3"
              >
                <span className="truncate font-mono text-xs" title={item.value}>
                  {item.value || "(empty)"}
                </span>
                <div
                  role="progressbar"
                  aria-label={`${item.value || "Empty value"} frequency`}
                  aria-valuemin={0}
                  aria-valuemax={maxCount}
                  aria-valuenow={item.count}
                  className="h-2 overflow-hidden rounded-full bg-muted"
                >
                  <div
                    className="h-full rounded-full bg-violet-500"
                    style={{ width: `${(item.count / maxCount) * 100}%` }}
                  />
                </div>
                <span className="w-12 text-right text-xs text-muted-foreground tabular-nums">
                  {numberFormat.format(item.count)}
                </span>
              </div>
            ))}
            <p className="border-t pt-3 text-xs text-muted-foreground">
              Counts are based on the bounded values recorded during ingestion;
              they are not a full distribution when a column has high
              cardinality.
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function NumericRangesCard({ columns }: { columns: DatasetColumnProfile[] }) {
  const numericColumns = columns.filter(
    (column) =>
      isNumericType(column.type) &&
      (column.minimum !== undefined || column.maximum !== undefined)
  )

  return (
    <Card>
      <CardHeader>
        <CardTitle>Numeric ranges</CardTitle>
        <CardDescription>
          Observed minimum and maximum values from ingestion, not a histogram.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {numericColumns.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No numeric range metadata is available.
          </p>
        ) : (
          <div className="grid gap-2 sm:grid-cols-2">
            {numericColumns.slice(0, 6).map((column) => (
              <div
                key={column.name}
                className="rounded-lg border bg-muted/20 p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <span
                    className="truncate text-xs font-medium"
                    title={column.name}
                  >
                    {column.name}
                  </span>
                  <Badge variant="outline">{column.type}</Badge>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-3">
                  <div className="min-w-0">
                    <p className="text-[10px] tracking-wide text-muted-foreground uppercase">
                      Minimum
                    </p>
                    <p
                      className="mt-1 truncate text-sm font-semibold tabular-nums"
                      title={String(column.minimum ?? "—")}
                    >
                      {formatProfileValue(column.minimum)}
                    </p>
                  </div>
                  <div className="min-w-0">
                    <p className="text-[10px] tracking-wide text-muted-foreground uppercase">
                      Maximum
                    </p>
                    <p
                      className="mt-1 truncate text-sm font-semibold tabular-nums"
                      title={String(column.maximum ?? "—")}
                    >
                      {formatProfileValue(column.maximum)}
                    </p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
        {numericColumns.length > 6 && (
          <p className="mt-3 text-xs text-muted-foreground">
            Showing 6 of {numericColumns.length} numeric columns.
          </p>
        )}
      </CardContent>
    </Card>
  )
}

export function DatasetExplorer({
  rowCount,
  columnCount,
  columns,
}: {
  rowCount: number | null
  columnCount: number | null
  columns: DatasetColumnProfile[]
}) {
  const summary = summarizeDatasetProfile(rowCount, columns)

  return (
    <section aria-labelledby="dataset-explorer-title" className="space-y-4">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <p className="text-sm font-medium text-primary">Dataset insights</p>
          <h3
            id="dataset-explorer-title"
            className="text-xl font-semibold tracking-tight"
          >
            Explore your data
          </h3>
          <p className="text-sm text-muted-foreground">
            A visual summary of the profile generated when this version was
            ingested.
          </p>
        </div>
        <Badge variant="secondary" className="w-fit">
          Ingestion profile
        </Badge>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Rows"
          value={rowCount === null ? "—" : numberFormat.format(rowCount)}
          detail="Processed records"
          icon={Rows3}
        />
        <MetricCard
          label="Columns"
          value={columnCount === null ? "—" : numberFormat.format(columnCount)}
          detail="Profiled fields"
          icon={Database}
        />
        <MetricCard
          label="Missing cells"
          value={numberFormat.format(summary.missingCells)}
          detail={
            summary.missingPercent === null
              ? "Missing-value rate unavailable"
              : `${percentFormat.format(summary.missingPercent)}% of profiled cells`
          }
          icon={Activity}
        />
        <MetricCard
          label="Numeric columns"
          value={numberFormat.format(summary.numericColumns)}
          detail="Integer and floating-point fields"
          icon={Hash}
        />
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <ColumnTypeCard
          typeCounts={summary.typeCounts}
          totalColumns={columns.length}
        />
        <MissingValuesCard rowCount={rowCount} columns={columns} />
        <CategoricalValuesCard columns={columns} />
        <NumericRangesCard columns={columns} />
      </div>
    </section>
  )
}
