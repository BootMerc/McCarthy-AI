import { http, HttpResponse } from "msw"
import { expect, it } from "vitest"
import { MemoryRouter } from "react-router"

import { ApiStatus } from "@/components/layout/api-status"
import { DashboardPage } from "@/features/dashboard/dashboard-page"
import { createApiClient } from "@/lib/api/client"
import { renderWithProviders } from "@/test/render-with-providers"
import { server } from "@/test/server"

const API = "http://localhost/api"

function renderDashboard() {
  return renderWithProviders(
    <MemoryRouter>
      <DashboardPage />
    </MemoryRouter>
  )
}

function mockOverviewData({
  datasetTotal = 0,
  experimentTotal = 0,
  jobs = [],
}: {
  datasetTotal?: number
  experimentTotal?: number
  jobs?: {
    id: string
    status: "queued" | "running" | "succeeded" | "failed" | "cancelled"
    task_type: "classification" | "regression"
    algorithm_id: string
    matrix_format: "dense" | "sparse"
    artifact_available: boolean
    artifact_size_bytes: number | null
    created_at: string
    started_at: string | null
    completed_at: string | null
  }[]
} = {}) {
  server.use(
    http.get(`${API}/datasets`, () =>
      HttpResponse.json({
        items: [],
        total: datasetTotal,
        limit: 25,
        offset: 0,
      })
    ),
    http.get(`${API}/training-jobs`, () =>
      HttpResponse.json({
        items: jobs,
        total: experimentTotal,
        limit: 25,
        offset: 0,
      })
    )
  )
}

it("shows recent experiment activity in an open, unboxed Overview", async () => {
  mockOverviewData({
    datasetTotal: 4,
    experimentTotal: 6,
    jobs: [
      {
        id: "run-1",
        status: "succeeded",
        task_type: "classification",
        algorithm_id: "random_forest_classifier",
        matrix_format: "dense",
        artifact_available: true,
        artifact_size_bytes: 1024,
        created_at: "2026-12-30T02:00:00Z",
        started_at: "2026-12-30T02:00:10Z",
        completed_at: "2026-12-30T02:01:00Z",
      },
      {
        id: "run-2",
        status: "running",
        task_type: "regression",
        algorithm_id: "linear_regression",
        matrix_format: "dense",
        artifact_available: false,
        artifact_size_bytes: null,
        created_at: "2026-12-30T01:00:00Z",
        started_at: "2026-12-30T01:00:10Z",
        completed_at: null,
      },
    ],
  })

  const { findByText, getByRole, queryByText } = renderDashboard()

  expect(
    getByRole("heading", { name: "Build something intelligent." })
  ).toBeInTheDocument()
  expect(await findByText("Random Forest Classifier")).toBeInTheDocument()
  expect(await findByText("Linear Regression")).toBeInTheDocument()
  expect(
    getByRole("link", { name: /Random Forest Classifier/ })
  ).toHaveAttribute("href", "/training-jobs/run-1")
  expect(queryByText("Start with a dataset")).not.toBeInTheDocument()
  expect(queryByText("Your workspace is ready")).not.toBeInTheDocument()
  expect(queryByText("Quick actions")).not.toBeInTheDocument()
  expect(queryByText("Workspace drawer")).not.toBeInTheDocument()
})

it("offers the appropriate next action when there are no experiment runs", async () => {
  mockOverviewData({ datasetTotal: 3 })

  const { findByText, getByRole } = renderDashboard()

  expect(await findByText("No experiment activity yet")).toBeInTheDocument()
  expect(getByRole("link", { name: "Create an experiment" })).toHaveAttribute(
    "href",
    "/experiments/new"
  )
})

it("directs an empty workspace to upload its first dataset", async () => {
  mockOverviewData()

  const { findByText, getByRole } = renderDashboard()

  expect(await findByText("No experiment activity yet")).toBeInTheDocument()
  expect(getByRole("link", { name: "Upload a dataset" })).toHaveAttribute(
    "href",
    "/datasets"
  )
})

it("shows API health from the typed backend response", async () => {
  server.use(
    http.get(`${API}/health/ready`, () =>
      HttpResponse.json({ status: "ready" })
    )
  )

  const { findByText } = renderWithProviders(
    <ApiStatus client={createApiClient(API)} />
  )

  expect(await findByText("API connected")).toBeInTheDocument()
})
