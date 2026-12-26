import { ArrowLeft, ArrowRight, Cpu, ShieldCheck } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import type {
  TrainingAlgorithm,
  TrainingAlgorithmParameter,
} from "@/features/training/training-api"

type AlgorithmValue = string | number | boolean | null
export type AlgorithmParameterValue = AlgorithmValue | ""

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

function parameterValue(
  parameter: TrainingAlgorithmParameter,
  values: Record<string, AlgorithmParameterValue>
): AlgorithmParameterValue {
  return Object.prototype.hasOwnProperty.call(values, parameter.name)
    ? values[parameter.name]
    : parameter.default
}

function isParameterValid(
  parameter: TrainingAlgorithmParameter,
  value: AlgorithmParameterValue
) {
  if (value === "") return false
  if (value === null) {
    return (
      parameter.nullable ||
      (parameter.kind === "choice" && parameter.choices.includes(null))
    )
  }
  if (parameter.kind === "boolean") return typeof value === "boolean"
  if (parameter.kind === "integer") {
    return (
      typeof value === "number" &&
      Number.isInteger(value) &&
      (parameter.minimum === null || value >= parameter.minimum) &&
      (parameter.maximum === null || value <= parameter.maximum)
    )
  }
  if (parameter.kind === "number") {
    return (
      typeof value === "number" &&
      Number.isFinite(value) &&
      (parameter.minimum === null || value >= parameter.minimum) &&
      (parameter.maximum === null || value <= parameter.maximum)
    )
  }
  return parameter.choices.some(
    (choice) => typeof choice === typeof value && Object.is(choice, value)
  )
}

export function ExperimentAlgorithmStep({
  algorithms,
  selectedAlgorithmId,
  parameters,
  matrixFormat,
  memoryEstimateBytes,
  memoryBudgetBytes,
  submitting,
  error,
  onAlgorithmChange,
  onParameterChange,
  onSubmit,
  onBack,
}: {
  algorithms: TrainingAlgorithm[]
  selectedAlgorithmId: string
  parameters: Record<string, AlgorithmParameterValue>
  matrixFormat: "dense" | "sparse"
  memoryEstimateBytes: number
  memoryBudgetBytes: number
  submitting: boolean
  error: string | null
  onAlgorithmChange: (algorithm: TrainingAlgorithm) => void
  onParameterChange: (name: string, value: AlgorithmParameterValue) => void
  onSubmit: () => void
  onBack: () => void
}) {
  const available = algorithms.filter((algorithm) => algorithm.available)
  const selectedAlgorithm =
    algorithms.find((algorithm) => algorithm.id === selectedAlgorithmId) ??
    available[0]
  const restrictions =
    selectedAlgorithm?.sparse_restrictions.filter((restriction) => {
      const parameter = selectedAlgorithm.parameters.find(
        (item) => item.name === restriction.parameter
      )
      if (!parameter) return false
      const value = parameterValue(parameter, parameters)
      return restriction.disallowed_values.some(
        (blocked) =>
          typeof blocked === typeof value && Object.is(blocked, value)
      )
    }) ?? []
  const parameterErrors =
    selectedAlgorithm?.parameters.filter(
      (parameter) =>
        !isParameterValid(parameter, parameterValue(parameter, parameters))
    ) ?? []
  const sparseError =
    matrixFormat === "sparse" &&
    selectedAlgorithm &&
    !selectedAlgorithm.sparse_supported
      ? `${selectedAlgorithm.display_name} does not support sparse input.`
      : restrictions[0]?.message
  const canSubmit =
    Boolean(selectedAlgorithm?.available) &&
    parameterErrors.length === 0 &&
    !sparseError &&
    !submitting

  function renderParameter(parameter: TrainingAlgorithmParameter) {
    const value = parameterValue(parameter, parameters)
    const id = `training-parameter-${parameter.name}`

    if (parameter.kind === "boolean") {
      return (
        <label
          key={parameter.name}
          className="flex items-start gap-3 rounded-lg border p-3"
        >
          <input
            id={id}
            type="checkbox"
            checked={value === true}
            onChange={(event) =>
              onParameterChange(parameter.name, event.target.checked)
            }
            className="mt-1 size-4 accent-primary"
          />
          <span className="min-w-0 space-y-1">
            <span className="block text-sm font-medium">{parameter.name}</span>
            <span className="block text-xs leading-5 text-muted-foreground">
              {parameter.description}
            </span>
          </span>
        </label>
      )
    }

    if (parameter.kind === "choice") {
      const selectedValue = value === null ? "__null__" : String(value)
      return (
        <div key={parameter.name} className="space-y-2">
          <label htmlFor={id} className="text-sm font-medium">
            {parameter.name}
          </label>
          <select
            id={id}
            value={selectedValue}
            onChange={(event) => {
              const nextValue =
                event.target.value === "__null__"
                  ? null
                  : (parameter.choices.find(
                      (choice) => String(choice) === event.target.value
                    ) ?? event.target.value)
              onParameterChange(parameter.name, nextValue)
            }}
            className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20"
          >
            {parameter.choices.map((choice, index) => (
              <option
                key={`${parameter.name}-${index}`}
                value={choice === null ? "__null__" : String(choice)}
              >
                {choice === null ? "None" : String(choice)}
              </option>
            ))}
          </select>
          <p className="text-xs leading-5 text-muted-foreground">
            {parameter.description}
          </p>
        </div>
      )
    }

    return (
      <div key={parameter.name} className="space-y-2">
        <label htmlFor={id} className="text-sm font-medium">
          {parameter.name}
        </label>
        <input
          id={id}
          type="number"
          value={value === null ? "" : String(value)}
          min={parameter.minimum ?? undefined}
          max={parameter.maximum ?? undefined}
          step={parameter.kind === "integer" ? 1 : "any"}
          onChange={(event) =>
            onParameterChange(
              parameter.name,
              event.target.value === ""
                ? parameter.nullable
                  ? null
                  : ""
                : Number(event.target.value)
            )
          }
          className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20"
        />
        <p className="text-xs leading-5 text-muted-foreground">
          {parameter.description}
          {parameter.minimum !== null || parameter.maximum !== null
            ? ` Range: ${parameter.minimum ?? "−∞"} to ${parameter.maximum ?? "∞"}.`
            : ""}
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="grid size-9 place-items-center rounded-lg bg-primary/10 text-primary">
              <Cpu className="size-4" aria-hidden="true" />
            </div>
            <div className="space-y-1">
              <CardTitle>Choose an algorithm</CardTitle>
              <CardDescription>
                Select an estimator for this task and review its supported
                options before training.
              </CardDescription>
            </div>
            <Badge variant="outline" className="ml-auto shrink-0">
              {algorithms.length} catalog entries
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-5">
          {algorithms.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No algorithms are defined for this prediction task.
            </p>
          ) : (
            <div className="space-y-2">
              <label
                htmlFor="training-algorithm"
                className="text-sm font-medium"
              >
                Estimator
              </label>
              <select
                id="training-algorithm"
                value={selectedAlgorithm?.id ?? ""}
                onChange={(event) => {
                  const next = algorithms.find(
                    (item) => item.id === event.target.value
                  )
                  if (next) onAlgorithmChange(next)
                }}
                className="h-11 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20"
              >
                {algorithms.map((algorithm) => (
                  <option
                    key={algorithm.id}
                    value={algorithm.id}
                    disabled={!algorithm.available}
                  >
                    {algorithm.display_name}
                    {algorithm.available ? "" : " · unavailable"}
                  </option>
                ))}
              </select>
              {selectedAlgorithm && !selectedAlgorithm.available && (
                <p className="text-xs text-muted-foreground">
                  {selectedAlgorithm.unavailable_reason}
                </p>
              )}
            </div>
          )}

          {selectedAlgorithm && (
            <>
              <div className="flex flex-wrap gap-2">
                <Badge variant="secondary">{selectedAlgorithm.task_type}</Badge>
                <Badge variant="outline">{matrixFormat} matrix</Badge>
                <Badge variant="outline">
                  {selectedAlgorithm.sparse_supported
                    ? "Sparse supported"
                    : "Dense only"}
                </Badge>
              </div>

              {selectedAlgorithm.parameters.length > 0 ? (
                <div className="space-y-3 border-t pt-4">
                  <div>
                    <h3 className="text-sm font-semibold">Estimator options</h3>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Defaults come directly from the backend catalog.
                      Runtime-only settings remain server-controlled.
                    </p>
                  </div>
                  <div className="grid gap-4 sm:grid-cols-2">
                    {selectedAlgorithm.parameters.map(renderParameter)}
                  </div>
                </div>
              ) : null}
            </>
          )}

          <div className="grid gap-3 rounded-lg border bg-muted/20 p-4 sm:grid-cols-2">
            <div>
              <p className="text-xs text-muted-foreground">
                Estimated training memory
              </p>
              <p className="mt-1 text-lg font-semibold tabular-nums">
                {formatBytes(memoryEstimateBytes)}
              </p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">
                Configured training budget
              </p>
              <p className="mt-1 text-lg font-semibold tabular-nums">
                {formatBytes(memoryBudgetBytes)}
              </p>
            </div>
          </div>

          {sparseError && (
            <div
              role="alert"
              className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive"
            >
              {sparseError}
            </div>
          )}
          {parameterErrors.length > 0 && (
            <div
              role="alert"
              className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive"
            >
              Check these estimator options:{" "}
              {parameterErrors.map((item) => item.name).join(", ")}.
            </div>
          )}
          {error && (
            <div
              role="alert"
              className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive"
            >
              {error}
            </div>
          )}

          <div className="flex items-start gap-2 rounded-lg border border-dashed bg-muted/30 p-3 text-xs leading-5 text-muted-foreground">
            <ShieldCheck
              className="mt-0.5 size-4 shrink-0"
              aria-hidden="true"
            />
            The server validates the selected estimator, parameters, data
            snapshot, queue capacity and memory budget again before accepting
            the run.
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t pt-4">
            <Button
              type="button"
              variant="outline"
              onClick={onBack}
              disabled={submitting}
            >
              <ArrowLeft aria-hidden="true" /> Back to preview
            </Button>
            <Button type="button" onClick={onSubmit} disabled={!canSubmit}>
              {submitting ? "Submitting training job…" : "Start training"}
              <ArrowRight aria-hidden="true" />
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
