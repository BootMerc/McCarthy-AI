import type { DatasetColumnProfile } from "@/features/datasets/datasets-api"

export type MissingValueStrategy =
  "mean" | "median" | "most_frequent" | "constant" | "drop_rows"

export type CategoricalEncoding = "one_hot" | "ordinal"

export type FeatureConfiguration = {
  included: boolean
  missingStrategy: MissingValueStrategy
  fillValue: string
  encoding: CategoricalEncoding
  ordinalCategories: string[]
}

export type FeatureConfigurationMap = Record<string, FeatureConfiguration>

export function isNumericFeature(type: string) {
  return /^(?:u?int(?:8|16|32|64)?|integer|float(?:16|32|64)?|double|decimal|numeric|number|long|short)$/i.test(
    type.trim()
  )
}

export function getFeatureExclusionReason(
  column: DatasetColumnProfile,
  rowCount: number | null
): string | null {
  const type = column.type.trim().toLowerCase()
  if (type === "date" || type === "datetime") {
    return "Date/time columns are excluded by default."
  }
  if (
    /(^|[_\s-])(id|uuid|guid|key)$/i.test(column.name) ||
    /(?:Id|ID|Uuid|UUID|Guid|GUID|Key)$/.test(column.name)
  ) {
    return "This column name suggests an identifier."
  }
  if (
    type === "string" &&
    column.distinct_count_lower_bound >= 100 &&
    (rowCount === null || column.distinct_count_lower_bound >= rowCount * 0.8)
  ) {
    return "This column may be free text or high-cardinality."
  }
  return null
}

export function createDefaultFeatureConfigurations(
  columns: DatasetColumnProfile[],
  rowCount: number | null
): FeatureConfigurationMap {
  return Object.fromEntries(
    columns.map((column) => {
      const numeric = isNumericFeature(column.type)
      return [
        column.name,
        {
          included: getFeatureExclusionReason(column, rowCount) === null,
          missingStrategy: numeric ? "mean" : "most_frequent",
          fillValue: "0",
          encoding: "one_hot",
          ordinalCategories: [],
        } satisfies FeatureConfiguration,
      ]
    })
  )
}

export function parseOrdinalCategories(value: string): string[] {
  return value
    .split("\n")
    .map((category) => category.trim())
    .filter(Boolean)
}

export function validateFeatureConfigurations(
  columns: DatasetColumnProfile[],
  targetColumn: string,
  configurations: FeatureConfigurationMap
): string[] {
  const selected = columns.filter(
    (column) =>
      column.name !== targetColumn && configurations[column.name]?.included
  )
  const errors: string[] = []
  if (selected.length === 0) {
    errors.push("Select at least one feature column in addition to the target.")
  }

  for (const column of selected) {
    const configuration = configurations[column.name]
    if (
      configuration.missingStrategy === "constant" &&
      !configuration.fillValue.trim()
    ) {
      errors.push(`Enter a replacement value for ${column.name}.`)
    } else if (
      configuration.missingStrategy === "constant" &&
      isNumericFeature(column.type) &&
      !Number.isFinite(Number(configuration.fillValue))
    ) {
      errors.push(`Enter a valid numeric replacement value for ${column.name}.`)
    }
    if (
      !isNumericFeature(column.type) &&
      configuration.encoding === "ordinal"
    ) {
      const categories = configuration.ordinalCategories
      if (categories.length === 0) {
        errors.push(`Enter the ordinal category order for ${column.name}.`)
      } else if (new Set(categories).size !== categories.length) {
        errors.push(`Ordinal categories for ${column.name} must be unique.`)
      } else if (
        column.distinct_count !== null &&
        column.distinct_count !== categories.length
      ) {
        errors.push(
          `The ordinal order for ${column.name} must contain all ${column.distinct_count} distinct categories.`
        )
      }
    }
  }
  return errors
}
