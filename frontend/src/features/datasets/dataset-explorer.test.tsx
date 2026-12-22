import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import {
  DatasetExplorer,
  getMissingValueColumns,
  summarizeDatasetProfile,
} from "@/features/datasets/dataset-explorer"
import type { DatasetColumnProfile } from "@/features/datasets/datasets-api"

function column(
  name: string,
  type: string,
  nullCount = 0
): DatasetColumnProfile {
  return {
    name,
    type,
    null_count: nullCount,
    distinct_count: 2,
    distinct_count_lower_bound: 2,
    examples: ["first", "second"],
  }
}

describe("dataset exploration summaries", () => {
  it("groups column types and calculates missing-cell totals", () => {
    const columns = [
      column("amount", "float", 1),
      column("quantity", "integer"),
      column("region", "string", 2),
      column("active", "boolean"),
      column("created_at", "datetime"),
      column("reference", "unknown"),
    ]

    expect(summarizeDatasetProfile(10, columns)).toEqual({
      missingCells: 3,
      missingPercent: 5,
      numericColumns: 2,
      typeCounts: [
        { label: "Numeric", count: 2 },
        { label: "Categorical", count: 2 },
        { label: "Date and time", count: 1 },
        { label: "Other", count: 1 },
      ],
    })
  })

  it("sorts the most incomplete columns and keeps the chart bounded", () => {
    const columns = Array.from({ length: 8 }, (_, index) =>
      column(`field_${index + 1}`, "float", index + 1)
    )

    expect(getMissingValueColumns(10, columns)).toEqual([
      { name: "field_8", nullCount: 8, percent: 80 },
      { name: "field_7", nullCount: 7, percent: 70 },
      { name: "field_6", nullCount: 6, percent: 60 },
      { name: "field_5", nullCount: 5, percent: 50 },
      { name: "field_4", nullCount: 4, percent: 40 },
      { name: "field_3", nullCount: 3, percent: 30 },
    ])
  })

  it("does not invent a percentage when the row count is unavailable", () => {
    const summary = summarizeDatasetProfile(null, [
      column("amount", "float", 2),
    ])
    const missing = getMissingValueColumns(null, [column("amount", "float", 2)])

    expect(summary.missingCells).toBe(2)
    expect(summary.missingPercent).toBeNull()
    expect(missing).toEqual([{ name: "amount", nullCount: 2, percent: null }])
  })

  it("shows deliberate empty states when the ingestion profile is missing", () => {
    render(<DatasetExplorer rowCount={0} columnCount={0} columns={[]} />)

    expect(
      screen.getByText("No column metadata is available.")
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        "No missing-value profile is available for this version."
      )
    ).toBeInTheDocument()
    expect(
      screen.getByText("No categorical frequency profile")
    ).toBeInTheDocument()
    expect(
      screen.getByText("No numeric range metadata is available.")
    ).toBeInTheDocument()
  })

  it("reports all affected columns while keeping the missingness chart bounded", () => {
    const columns = Array.from({ length: 8 }, (_, index) =>
      column(`field_${index + 1}`, "float", index + 1)
    )

    render(<DatasetExplorer rowCount={20} columnCount={8} columns={columns} />)

    expect(screen.getByText("8 affected")).toBeInTheDocument()
    expect(
      screen.getByText("Showing the 6 most affected of 8 columns.")
    ).toBeInTheDocument()
  })
})
