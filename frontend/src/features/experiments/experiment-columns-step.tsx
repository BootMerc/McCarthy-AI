import { AlertTriangle, Columns3, Info } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  getFeatureExclusionReason,
  isNumericFeature,
  parseOrdinalCategories,
  type FeatureConfigurationMap,
  type MissingValueStrategy,
} from "@/features/experiments/experiment-configuration"
import type { DatasetColumnProfile } from "@/features/datasets/datasets-api"

const controlClassName =
  "h-9 w-full rounded-md border bg-background px-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20"

export function ExperimentColumnsStep({
  columns,
  rowCount,
  targetColumn,
  configurations,
  onChange,
  removeDuplicates,
  onRemoveDuplicatesChange,
}: {
  columns: DatasetColumnProfile[]
  rowCount: number | null
  targetColumn: string
  configurations: FeatureConfigurationMap
  onChange: (
    column: string,
    patch: Partial<FeatureConfigurationMap[string]>
  ) => void
  removeDuplicates: boolean
  onRemoveDuplicatesChange: (value: boolean) => void
}) {
  const featureColumns = columns.filter(
    (column) => column.name !== targetColumn
  )
  const selectedCount = featureColumns.filter(
    (column) => configurations[column.name]?.included
  ).length

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-3">
          <div className="grid size-9 place-items-center rounded-lg bg-muted text-muted-foreground">
            <Columns3 className="size-4" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <CardTitle>Select features and configure cleaning</CardTitle>
            <CardDescription>
              Choose which columns the model may use and define how missing
              values and categorical data should be handled.
            </CardDescription>
          </div>
          <Badge variant="outline" className="ml-auto shrink-0">
            {selectedCount} selected
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="rounded-lg border bg-muted/30 p-3 text-sm">
          <p className="font-medium">Target: {targetColumn}</p>
          <p className="mt-1 text-xs leading-5 text-muted-foreground">
            The target is never used as an input feature. Rows with a missing
            target are always removed before splitting and will be reported
            during preparation.
          </p>
        </div>

        <label className="flex cursor-pointer items-start gap-3 rounded-lg border p-3">
          <input
            type="checkbox"
            checked={removeDuplicates}
            onChange={(event) => onRemoveDuplicatesChange(event.target.checked)}
            className="mt-0.5 size-4 accent-primary"
          />
          <span className="space-y-1">
            <span className="block text-sm font-medium">
              Remove duplicate rows
            </span>
            <span className="block text-xs leading-5 text-muted-foreground">
              Exact duplicates across the selected features and target are
              removed before splitting. This operation is not repeated at
              inference.
            </span>
          </span>
        </label>

        <div className="space-y-3">
          <div>
            <h3 className="text-sm font-semibold">Feature columns</h3>
            <p className="mt-1 text-xs text-muted-foreground">
              The target column is excluded. Columns flagged as date/time,
              identifier-like, or possibly free text start unchecked.
            </p>
          </div>
          {featureColumns.length === 0 ? (
            <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
              No other columns are available as features.
            </p>
          ) : (
            <div className="space-y-3">
              {featureColumns.map((column) => {
                const configuration = configurations[column.name]
                if (!configuration) return null
                const numeric = isNumericFeature(column.type)
                const exclusionReason = getFeatureExclusionReason(
                  column,
                  rowCount
                )
                return (
                  <section
                    key={column.name}
                    className="space-y-3 rounded-lg border p-3"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <label className="flex min-w-0 cursor-pointer items-start gap-3">
                        <input
                          type="checkbox"
                          checked={configuration.included}
                          onChange={(event) =>
                            onChange(column.name, {
                              included: event.target.checked,
                            })
                          }
                          className="mt-1 size-4 accent-primary"
                          aria-label={`Use ${column.name} as a feature`}
                        />
                        <span className="min-w-0">
                          <span className="block text-sm font-medium break-words">
                            {column.name}
                          </span>
                          <span className="text-xs text-muted-foreground">
                            {column.type} · {column.null_count.toLocaleString()}{" "}
                            missing
                          </span>
                        </span>
                      </label>
                      <Badge variant="secondary">
                        {numeric
                          ? "Numeric"
                          : column.type === "date" || column.type === "datetime"
                            ? "Date/time"
                            : "Categorical"}
                      </Badge>
                    </div>

                    {exclusionReason && (
                      <p className="flex items-start gap-2 rounded-md bg-amber-500/10 px-2.5 py-2 text-xs leading-5 text-amber-800 dark:text-amber-200">
                        <AlertTriangle
                          className="mt-0.5 size-3.5 shrink-0"
                          aria-hidden="true"
                        />
                        {exclusionReason} Review before including it.
                      </p>
                    )}

                    {configuration.included && (
                      <div className="grid gap-3 border-t pt-3 sm:grid-cols-2">
                        <label className="space-y-1.5 text-xs font-medium">
                          Missing values
                          <select
                            className={controlClassName}
                            aria-label={`Missing value strategy for ${column.name}`}
                            value={configuration.missingStrategy}
                            onChange={(event) =>
                              onChange(column.name, {
                                missingStrategy: event.target
                                  .value as MissingValueStrategy,
                              })
                            }
                          >
                            {numeric ? (
                              <>
                                <option value="mean">Impute with mean</option>
                                <option value="median">
                                  Impute with median
                                </option>
                                <option value="constant">
                                  Impute with constant
                                </option>
                              </>
                            ) : (
                              <option value="most_frequent">
                                Impute with most frequent value
                              </option>
                            )}
                            {!numeric && (
                              <option value="constant">
                                Impute with constant
                              </option>
                            )}
                            <option value="drop_rows">
                              Drop rows missing this value
                            </option>
                          </select>
                        </label>

                        {!numeric && (
                          <label className="space-y-1.5 text-xs font-medium">
                            Categorical encoding
                            <select
                              className={controlClassName}
                              aria-label={`Encoding for ${column.name}`}
                              value={configuration.encoding}
                              onChange={(event) =>
                                onChange(column.name, {
                                  encoding: event.target.value as
                                    "one_hot" | "ordinal",
                                })
                              }
                            >
                              <option value="one_hot">One-hot encoding</option>
                              <option value="ordinal">Ordinal encoding</option>
                            </select>
                          </label>
                        )}

                        {configuration.missingStrategy === "constant" && (
                          <label className="space-y-1.5 text-xs font-medium">
                            Replacement value
                            <input
                              className={controlClassName}
                              aria-label={`Replacement value for ${column.name}`}
                              value={configuration.fillValue}
                              inputMode={numeric ? "decimal" : "text"}
                              onChange={(event) =>
                                onChange(column.name, {
                                  fillValue: event.target.value,
                                })
                              }
                              placeholder="Enter a value"
                            />
                          </label>
                        )}

                        {!numeric && configuration.encoding === "ordinal" && (
                          <label className="space-y-1.5 text-xs font-medium sm:col-span-2">
                            Ordinal category order
                            <textarea
                              className="min-h-24 w-full rounded-md border bg-background px-3 py-2 text-sm font-normal outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20"
                              aria-label={`Ordinal category order for ${column.name}`}
                              value={configuration.ordinalCategories.join("\n")}
                              onChange={(event) =>
                                onChange(column.name, {
                                  ordinalCategories: parseOrdinalCategories(
                                    event.target.value
                                  ),
                                })
                              }
                              placeholder={"Low\nMedium\nHigh"}
                            />
                            <span className="block font-normal text-muted-foreground">
                              Enter every category in its intended order, one
                              per line. The bounded profile is not used to
                              invent or infer this order.
                            </span>
                          </label>
                        )}
                      </div>
                    )}
                  </section>
                )
              })}
            </div>
          )}
        </div>

        <div className="flex items-start gap-2 rounded-lg bg-muted/40 p-3 text-xs leading-5 text-muted-foreground">
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          Imputation statistics will be learned from training rows only in a
          later preparation step. “Drop rows” and duplicate removal are
          dataset-level operations performed before splitting. Duplicate
          detection uses the selected features and target.
        </div>
      </CardContent>
    </Card>
  )
}
