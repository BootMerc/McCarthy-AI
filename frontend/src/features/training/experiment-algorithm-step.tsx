import { useState } from "react"
import {
  ArrowLeft,
  ArrowRight,
  CircleHelp,
  Cpu,
  ShieldCheck,
} from "lucide-react"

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
import {
  ALGORITHM_GUIDES,
  PARAMETER_GUIDANCE,
  getChoiceGuidance,
} from "@/features/training/experiment-algorithm-help"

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

function formatParameterValue(value: string | number | boolean | null) {
  return value === null ? "None" : String(value)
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
  const [expandedHelp, setExpandedHelp] = useState<string | null>(null)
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

  function parameterHelpKey(parameter: TrainingAlgorithmParameter) {
    return `parameter-${selectedAlgorithm?.id ?? "none"}-${parameter.name}`
  }

  function renderParameterHelpButton(parameter: TrainingAlgorithmParameter) {
    if (!selectedAlgorithm) return null
    const key = parameterHelpKey(parameter)
    const expanded = expandedHelp === key

    return (
      <Button
        type="button"
        size="xs"
        variant="ghost"
        aria-label={`Help for ${parameter.name}`}
        aria-expanded={expanded}
        aria-controls={`${key}-panel`}
        onClick={() =>
          setExpandedHelp((current) => (current === key ? null : key))
        }
      >
        <CircleHelp aria-hidden="true" /> Help
      </Button>
    )
  }

  function renderParameterHelpPanel(parameter: TrainingAlgorithmParameter) {
    const key = parameterHelpKey(parameter)
    if (expandedHelp !== key) return null
    const guidance =
      parameter.name === "max_depth" && !parameter.nullable
        ? "This estimator requires a finite depth limit. Smaller values constrain the model and can reduce overfitting; increase depth when validation results show that the model is missing useful patterns."
        : (PARAMETER_GUIDANCE[parameter.name] ??
          "Start with the catalog default, then compare alternatives on held-out data.")

    return (
      <div
        id={`${key}-panel`}
        className="space-y-2 rounded-lg border bg-muted/30 p-3 text-xs leading-5"
      >
        <p>
          <span className="font-semibold">What it controls: </span>
          {parameter.description}
        </p>
        <p>
          <span className="font-semibold">When to use: </span>
          {guidance}
        </p>
        <p>
          <span className="font-semibold">Catalog default: </span>
          {formatParameterValue(parameter.default)}
        </p>
        {parameter.kind === "choice" ? (
          <div className="space-y-1">
            <p className="font-semibold">Available values</p>
            <ul className="space-y-1">
              {parameter.choices.map((choice, index) => (
                <li key={`${parameter.name}-help-${index}`}>
                  <span className="font-medium">
                    {formatParameterValue(choice)}:
                  </span>{" "}
                  {getChoiceGuidance(
                    parameter,
                    choice,
                    selectedAlgorithm?.id
                  ) ?? "A supported option for this estimator."}
                </li>
              ))}
            </ul>
          </div>
        ) : parameter.kind === "boolean" ? (
          <p>
            <span className="font-semibold">Values: </span>
            True enables this behavior; False disables it.
          </p>
        ) : (
          <p>
            <span className="font-semibold">Allowed range: </span>
            {parameter.minimum === null
              ? "No minimum"
              : formatParameterValue(parameter.minimum)}
            {" to "}
            {parameter.maximum === null
              ? "No maximum"
              : formatParameterValue(parameter.maximum)}
            {parameter.nullable ? ". Leave blank to use None." : "."}
          </p>
        )}
      </div>
    )
  }

  function renderParameter(parameter: TrainingAlgorithmParameter) {
    const value = parameterValue(parameter, parameters)
    const id = `training-parameter-${parameter.name}`

    if (parameter.kind === "boolean") {
      return (
        <div key={parameter.name} className="space-y-2 rounded-lg border p-3">
          <div className="flex items-center gap-3">
            <input
              id={id}
              type="checkbox"
              checked={value === true}
              onChange={(event) =>
                onParameterChange(parameter.name, event.target.checked)
              }
              className="size-4 accent-primary"
            />
            <label htmlFor={id} className="text-sm font-medium">
              {parameter.name}
            </label>
            <div className="ml-auto">
              {renderParameterHelpButton(parameter)}
            </div>
          </div>
          {renderParameterHelpPanel(parameter)}
        </div>
      )
    }

    if (parameter.kind === "choice") {
      const selectedValue = value === null ? "__null__" : String(value)
      return (
        <div key={parameter.name} className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor={id} className="text-sm font-medium">
              {parameter.name}
            </label>
            {renderParameterHelpButton(parameter)}
          </div>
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
          {renderParameterHelpPanel(parameter)}
        </div>
      )
    }

    return (
      <div key={parameter.name} className="space-y-2">
        <div className="flex items-center justify-between gap-2">
          <label htmlFor={id} className="text-sm font-medium">
            {parameter.name}
          </label>
          {renderParameterHelpButton(parameter)}
        </div>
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
        {renderParameterHelpPanel(parameter)}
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
              {selectedAlgorithm && (
                <div className="flex justify-end">
                  <Button
                    type="button"
                    size="xs"
                    variant="ghost"
                    aria-expanded={expandedHelp === "estimator"}
                    aria-controls="training-estimator-help"
                    onClick={() =>
                      setExpandedHelp((current) =>
                        current === "estimator" ? null : "estimator"
                      )
                    }
                  >
                    <CircleHelp aria-hidden="true" /> Estimator guide
                  </Button>
                </div>
              )}
              {selectedAlgorithm && expandedHelp === "estimator" && (
                <div
                  id="training-estimator-help"
                  className="space-y-2 rounded-lg border bg-muted/30 p-3 text-xs leading-5"
                >
                  {(() => {
                    const guide = ALGORITHM_GUIDES[selectedAlgorithm.id]
                    return guide ? (
                      <>
                        <p>{guide.summary}</p>
                        <p>
                          <span className="font-semibold">
                            Best used when:{" "}
                          </span>
                          {guide.useWhen}
                        </p>
                        <p>
                          <span className="font-semibold">Trade-off: </span>
                          {guide.tradeOff}
                        </p>
                      </>
                    ) : (
                      <p>
                        {selectedAlgorithm.display_name} is a{" "}
                        {selectedAlgorithm.task_type} estimator. Compare it with
                        other available estimators on the same held-out split.
                      </p>
                    )
                  })()}
                </div>
              )}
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
