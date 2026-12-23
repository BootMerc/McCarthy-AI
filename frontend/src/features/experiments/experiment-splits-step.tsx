import { AlertTriangle, GitBranch, Info } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import type { DatasetColumnProfile } from "@/features/datasets/datasets-api"
import type {
  SplitConfiguration,
  StratificationAssessment,
} from "@/features/experiments/experiment-split-configuration"
import { ALGORITHM_COMPATIBILITY_RULES } from "@/features/experiments/algorithm-compatibility"

const fieldClassName =
  "h-9 w-full rounded-md border bg-background px-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20"

export function ExperimentSplitsStep({
  configuration,
  onChange,
  taskType,
  target,
  rowCount,
  stratification,
  selectedFeatures,
}: {
  configuration: SplitConfiguration
  onChange: (patch: Partial<SplitConfiguration>) => void
  taskType: "classification" | "regression"
  target: DatasetColumnProfile | undefined
  rowCount: number | null
  stratification: StratificationAssessment
  selectedFeatures: string[]
}) {
  const validationEnabled = configuration.validationPercent > 0
  const identifierLikeFeatures = selectedFeatures.filter(
    (name) =>
      /(^|[_\s-])(id|uuid|guid|key)$/i.test(name) ||
      /(?:Id|ID|Uuid|UUID|Guid|GUID|Key)$/.test(name)
  )
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="grid size-9 place-items-center rounded-lg bg-muted text-muted-foreground">
              <GitBranch className="size-4" aria-hidden="true" />
            </div>
            <div className="space-y-1">
              <CardTitle>Configure data splits</CardTitle>
              <CardDescription>
                Choose how the cleaned dataset is divided before preprocessing.
              </CardDescription>
            </div>
            <Badge variant="outline" className="ml-auto shrink-0">
              {configuration.trainPercent +
                configuration.validationPercent +
                configuration.testPercent}
              % total
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="grid gap-3 sm:grid-cols-3">
            {(
              [
                ["Training", "trainPercent"],
                ["Validation (optional)", "validationPercent"],
                ["Test", "testPercent"],
              ] as const
            ).map(([label, key]) => (
              <label key={key} className="space-y-1.5 text-xs font-medium">
                {label} (%)
                <input
                  className={fieldClassName}
                  type="number"
                  min={0}
                  max={100}
                  step={1}
                  aria-label={`${label} percentage`}
                  value={configuration[key]}
                  onChange={(event) =>
                    onChange({
                      [key]:
                        event.target.value === ""
                          ? 0
                          : Number(event.target.value),
                    })
                  }
                />
              </label>
            ))}
          </div>
          <div
            className="flex h-3 overflow-hidden rounded-full bg-muted"
            aria-label="Split allocation"
          >
            <div
              className="bg-primary"
              style={{ width: `${Math.max(0, configuration.trainPercent)}%` }}
            />
            <div
              className="bg-sky-500"
              style={{
                width: `${Math.max(0, configuration.validationPercent)}%`,
              }}
            />
            <div
              className="bg-amber-500"
              style={{ width: `${Math.max(0, configuration.testPercent)}%` }}
            />
          </div>
          <label className="flex items-start gap-3 rounded-lg border p-3">
            <input
              type="checkbox"
              className="mt-0.5 size-4 accent-primary"
              checked={validationEnabled}
              onChange={(event) =>
                onChange(
                  event.target.checked
                    ? {
                        trainPercent: 60,
                        validationPercent: 10,
                        testPercent: 30,
                      }
                    : {
                        trainPercent: 70,
                        validationPercent: 0,
                        testPercent: 30,
                      }
                )
              }
            />
            <span className="space-y-1">
              <span className="block text-sm font-medium">
                Use a separate validation split
              </span>
              <span className="block text-xs leading-5 text-muted-foreground">
                Validation is optional, reported separately, and reserved for
                early stopping only when a later algorithm supports it.
              </span>
            </span>
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="space-y-1.5 text-xs font-medium">
              Random seed
              <input
                className={fieldClassName}
                type="number"
                min={0}
                step={1}
                aria-label="Random seed"
                value={configuration.randomSeed}
                onChange={(event) =>
                  onChange({ randomSeed: Number(event.target.value || 0) })
                }
              />
            </label>
            <div className="space-y-1.5 text-xs">
              <p className="font-medium">Target</p>
              <p className="rounded-md border bg-muted/30 px-3 py-2 text-sm">
                {target?.name ?? "Not selected"} · {taskType}
              </p>
            </div>
          </div>
          {taskType === "classification" && (
            <div className="space-y-2 rounded-lg border p-3">
              <label className="flex items-start gap-3">
                <input
                  type="checkbox"
                  className="mt-0.5 size-4 accent-primary"
                  checked={configuration.stratify}
                  onChange={(event) =>
                    onChange({ stratify: event.target.checked })
                  }
                />
                <span className="space-y-1">
                  <span className="block text-sm font-medium">
                    Stratify by target class
                  </span>
                  <span className="block text-xs leading-5 text-muted-foreground">
                    Preserve class proportions across the splits when every
                    target class has at least two rows.
                  </span>
                </span>
              </label>
              <p
                className={`flex items-start gap-2 text-xs leading-5 ${stratification.status === "unavailable" ? "text-destructive" : "text-muted-foreground"}`}
              >
                {stratification.status === "unavailable" ? (
                  <AlertTriangle
                    className="mt-0.5 size-3.5 shrink-0"
                    aria-hidden="true"
                  />
                ) : (
                  <Info
                    className="mt-0.5 size-3.5 shrink-0"
                    aria-hidden="true"
                  />
                )}
                {stratification.reason}
              </p>
            </div>
          )}
          {taskType === "regression" && (
            <p className="rounded-lg bg-muted/40 p-3 text-xs leading-5 text-muted-foreground">
              Stratification is not available for regression targets. The split
              will be randomized using the configured seed.
            </p>
          )}
          <p className="text-xs leading-5 text-muted-foreground">
            Dataset-level duplicate removal, configured drop-rows operations,
            and missing-target removal happen before splitting. Imputation and
            encoding are fitted on training rows only, then applied unchanged to
            validation and test rows.
          </p>
          {rowCount !== null && (
            <p className="text-xs text-muted-foreground">
              Source version contains {rowCount.toLocaleString()} rows before
              configured cleaning.
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Algorithm compatibility rules</CardTitle>
          <CardDescription>
            The accepted compatibility metadata currently covers the documented
            sparse-input rules. The complete estimator catalog and executable
            gate are part of Phase 5.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {ALGORITHM_COMPATIBILITY_RULES.map((rule) => (
            <div
              key={rule.algorithm}
              className="grid gap-1 border-b pb-3 last:border-0 last:pb-0 sm:grid-cols-[10rem_1fr]"
            >
              <p className="text-sm font-medium">{rule.algorithm}</p>
              <div className="space-y-1">
                <Badge
                  variant={
                    rule.sparseInput === "supported" ? "secondary" : "outline"
                  }
                >
                  {rule.sparseInput === "supported"
                    ? "Sparse supported"
                    : "Option-dependent"}
                </Badge>
                <p className="text-xs leading-5 text-muted-foreground">
                  {rule.options}
                </p>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Training-only leakage audit</CardTitle>
          <CardDescription>
            Leakage findings must be calculated after the split, using training
            rows only.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2 text-xs leading-5 text-muted-foreground">
          {identifierLikeFeatures.length > 0 ? (
            <p className="rounded-md border border-amber-500/30 bg-amber-500/5 p-2 text-amber-800 dark:text-amber-200">
              Identifier-like feature names selected:{" "}
              {identifierLikeFeatures.join(", ")}. Review whether these columns
              encode information that would not be available at prediction time.
            </p>
          ) : (
            <p>
              No selected feature names currently match the identifier-like
              pattern.
            </p>
          )}
          <p>
            Preparation will also check near-perfect single-predictor
            relationships and features identical to the target.
          </p>
          <p>
            The current ingestion profile contains aggregate summaries, not
            row-level feature/target relationships. No leakage finding is
            claimed at this setup stage; the actual audit is deferred to data
            preparation.
          </p>
        </CardContent>
      </Card>
    </div>
  )
}
