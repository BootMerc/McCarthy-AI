import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { createMemoryRouter, RouterProvider } from "react-router"
import { describe, expect, it } from "vitest"

import { ExperimentComparisonPage } from "@/features/experiments/experiment-comparison-page"
import type { ExperimentComparison } from "@/features/training/training-api"
import { server } from "@/test/server"

const API = "http://localhost/api"
const firstId = "11111111-1111-4111-8111-111111111111"
const secondId = "22222222-2222-4222-8222-222222222222"

const comparison: ExperimentComparison = {
  primary_partition: "test",
  context: {
    dataset_id: "33333333-3333-4333-8333-333333333333",
    dataset_name: "Retail outcomes",
    dataset_version_id: "44444444-4444-4444-8444-444444444444",
    task_type: "classification",
    target_column: "converted",
    train_percent: 70,
    validation_percent: 0,
    test_percent: 30,
    random_seed: 42,
    stratify: true,
    remove_duplicates: false,
    drop_rows_columns: [],
  },
  runs: [
    {
      id: firstId,
      created_at: "2026-12-26T03:00:00Z",
      completed_at: "2026-12-26T03:00:10Z",
      algorithm_id: "logistic_regression",
      algorithm_parameters: { C: 1, solver: "lbfgs" },
      matrix_format: "dense",
      features: [
        {
          column: "region",
          missing_strategy: "most_frequent",
          fill_value: "unknown",
          encoding: "one_hot",
          ordinal_categories: [],
        },
      ],
      partitions: {
        train: { rows: 140, metrics: { accuracy: 0.95, f1_macro: 0.94 } },
        test: { rows: 60, metrics: { accuracy: 0.92, f1_macro: 0.9 } },
      },
    },
    {
      id: secondId,
      created_at: "2026-12-26T04:00:00Z",
      completed_at: "2026-12-26T04:00:10Z",
      algorithm_id: "random_forest",
      algorithm_parameters: { max_depth: 8, n_estimators: 200 },
      matrix_format: "sparse",
      features: [
        {
          column: "region",
          missing_strategy: "most_frequent",
          fill_value: "unknown",
          encoding: "ordinal",
          ordinal_categories: ["North", "South", "West"],
        },
      ],
      partitions: {
        train: { rows: 140, metrics: { accuracy: 0.98 } },
        test: { rows: 60, metrics: { accuracy: 0.9 } },
      },
    },
  ],
}

function renderComparison(
  initialPath = `/experiments/compare?runs=${firstId},${secondId}`
) {
  const router = createMemoryRouter(
    [
      { path: "/experiments/compare", element: <ExperimentComparisonPage /> },
      { path: "/experiments", element: <h1>Experiment history</h1> },
    ],
    { initialEntries: [initialPath] }
  )
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}

describe("experiment comparison page", () => {
  it("shows classification test metrics, missing values, shared context and configuration differences", async () => {
    server.use(
      http.post(API + "/training-jobs/compare", () =>
        HttpResponse.json(comparison)
      )
    )

    renderComparison()

    expect(
      await screen.findByRole("heading", { name: "Experiment comparison" })
    ).toBeInTheDocument()
    expect(screen.getByText("Retail outcomes")).toBeInTheDocument()
    expect(screen.getByText("converted")).toBeInTheDocument()
    expect(
      screen.getByRole("heading", { name: "Test-set metrics" })
    ).toBeInTheDocument()
    expect(screen.getAllByText("Macro F1")).toHaveLength(2)
    expect(screen.getAllByLabelText("Not available")).toHaveLength(2)
    expect(
      screen.getByText("Training and validation metrics")
    ).toBeInTheDocument()
    expect(screen.getByText("Configuration differences")).toBeInTheDocument()
    expect(screen.getByText("lbfgs")).toBeInTheDocument()
    expect(screen.getByText("200")).toBeInTheDocument()
    expect(screen.getByText(/North → South → West/)).toBeInTheDocument()
    expect(screen.getByText("sparse matrix")).toBeInTheDocument()
  })

  it("shows a loading state while the comparison request is pending", async () => {
    server.use(
      http.post(API + "/training-jobs/compare", async () => {
        await new Promise((resolve) => setTimeout(resolve, 40))
        return HttpResponse.json(comparison)
      })
    )

    renderComparison()
    expect(screen.getByRole("status")).toHaveTextContent(
      "Preparing your experiment comparison"
    )
    expect(
      await screen.findByRole("heading", { name: "Experiment comparison" })
    ).toBeInTheDocument()
  })

  it("keeps regression metrics task-specific and omits unavailable partitions", async () => {
    const regressionMetrics: Record<string, number>[] = [
      { mae: 2.1, rmse: 3.4, r2: 0.82 },
      { mae: 2.3, mse: 12, r2: 0.8 },
    ]
    const regressionComparison: ExperimentComparison = {
      ...comparison,
      context: {
        ...comparison.context,
        task_type: "regression",
        target_column: "revenue",
      },
      runs: comparison.runs.map((run, index) => ({
        ...run,
        partitions: {
          test: {
            rows: 60,
            metrics: regressionMetrics[index],
          },
        },
      })),
    }
    server.use(
      http.post(API + "/training-jobs/compare", () =>
        HttpResponse.json(regressionComparison)
      )
    )

    renderComparison()

    expect(await screen.findByText("Mean absolute error")).toBeInTheDocument()
    expect(screen.getByText("Mean squared error")).toBeInTheDocument()
    expect(screen.getByText("Root mean squared error")).toBeInTheDocument()
    expect(screen.queryByText("Accuracy")).not.toBeInTheDocument()
    expect(
      screen.queryByText("Training and validation metrics")
    ).not.toBeInTheDocument()
    expect(
      screen.getByText("No training or validation metrics")
    ).toBeInTheDocument()
  })

  it("explains incompatible run selections and provides a way back to history", async () => {
    server.use(
      http.post(API + "/training-jobs/compare", () =>
        HttpResponse.json(
          {
            error: {
              code: "comparison_context_mismatch",
              message:
                "The selected runs do not share the same evaluation context: target column.",
              remedies: ["Select runs with the same target column."],
              request_id: "test-request",
            },
          },
          { status: 422 }
        )
      )
    )

    renderComparison()

    expect(
      await screen.findByText("Comparison unavailable")
    ).toBeInTheDocument()
    expect(screen.getByRole("alert")).toHaveTextContent(
      /same dataset version with the same target and split settings/i
    )
    expect(
      screen.getByRole("link", { name: "Back to experiments" })
    ).toHaveAttribute("href", "/experiments")
  })

  it("rejects a malformed or unbounded comparison URL without calling the API", async () => {
    let requestSeen = false
    server.use(
      http.post(API + "/training-jobs/compare", () => {
        requestSeen = true
        return HttpResponse.json(comparison)
      })
    )

    renderComparison("/experiments/compare?runs=not-a-uuid")

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "two to four distinct valid experiment run IDs"
    )
    expect(requestSeen).toBe(false)
  })
})
