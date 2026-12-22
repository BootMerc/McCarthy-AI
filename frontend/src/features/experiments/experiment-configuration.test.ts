import { describe, expect, it } from "vitest"

import {
  createDefaultFeatureConfigurations,
  getFeatureExclusionReason,
  parseOrdinalCategories,
  validateFeatureConfigurations,
} from "@/features/experiments/experiment-configuration"
import type { DatasetColumnProfile } from "@/features/datasets/datasets-api"

function column(
  name: string,
  type: string,
  overrides: Partial<DatasetColumnProfile> = {}
): DatasetColumnProfile {
  return {
    name,
    type,
    null_count: 0,
    distinct_count: 3,
    distinct_count_lower_bound: 3,
    examples: [],
    ...overrides,
  }
}

describe("experiment feature configuration", () => {
  it("defaults date, identifier-like, and high-cardinality text columns to excluded", () => {
    const columns = [
      column("created_at", "datetime"),
      column("customer_id", "string", { distinct_count_lower_bound: 250 }),
      column("accountId", "string", { distinct_count_lower_bound: 250 }),
      column("notes", "string", {
        distinct_count: null,
        distinct_count_lower_bound: 240,
      }),
      column("region", "string"),
      column("revenue", "float"),
    ]
    const defaults = createDefaultFeatureConfigurations(columns, 250)

    expect(defaults.created_at.included).toBe(false)
    expect(defaults.customer_id.included).toBe(false)
    expect(defaults.accountId.included).toBe(false)
    expect(defaults.notes.included).toBe(false)
    expect(defaults.region.included).toBe(true)
    expect(defaults.revenue.included).toBe(true)
    expect(defaults.revenue.missingStrategy).toBe("mean")
    expect(defaults.region.missingStrategy).toBe("most_frequent")
  })

  it("explains why a column was excluded by default", () => {
    expect(getFeatureExclusionReason(column("event_date", "date"), 50)).toMatch(
      /date\/time/i
    )
    expect(
      getFeatureExclusionReason(column("account_id", "integer"), 50)
    ).toMatch(/identifier/i)
    expect(
      getFeatureExclusionReason(
        column("comments", "string", { distinct_count_lower_bound: 100 }),
        100
      )
    ).toMatch(/free text or high-cardinality/i)
  })

  it("parses ordinal categories one per line without empty entries", () => {
    expect(parseOrdinalCategories("Low\n Medium \n\nHigh\n")).toEqual([
      "Low",
      "Medium",
      "High",
    ])
  })

  it("requires a selected feature and a complete unique ordinal order", () => {
    const columns = [column("target", "string"), column("priority", "string")]
    const configurations = createDefaultFeatureConfigurations(columns, 10)
    expect(
      validateFeatureConfigurations(columns, "target", configurations)
    ).toEqual([])

    configurations.priority.included = false
    expect(
      validateFeatureConfigurations(columns, "target", configurations)
    ).toContain("Select at least one feature column in addition to the target.")

    configurations.priority.included = true
    configurations.priority.encoding = "ordinal"
    expect(
      validateFeatureConfigurations(columns, "target", configurations)
    ).toContain("Enter the ordinal category order for priority.")

    configurations.priority.ordinalCategories = ["Low", "Low", "High"]
    expect(
      validateFeatureConfigurations(columns, "target", configurations)
    ).toContain("Ordinal categories for priority must be unique.")

    configurations.priority.ordinalCategories = ["Low", "Medium"]
    expect(
      validateFeatureConfigurations(columns, "target", configurations)
    ).toContain(
      "The ordinal order for priority must contain all 3 distinct categories."
    )
  })

  it("rejects an invalid numeric constant imputation value", () => {
    const columns = [column("target", "float"), column("revenue", "float")]
    const configurations = createDefaultFeatureConfigurations(columns, 10)
    configurations.revenue.missingStrategy = "constant"
    configurations.revenue.fillValue = "not-a-number"

    expect(
      validateFeatureConfigurations(columns, "target", configurations)
    ).toContain("Enter a valid numeric replacement value for revenue.")
  })
})
