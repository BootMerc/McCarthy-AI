import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { http, HttpResponse } from "msw"
import { createMemoryRouter, RouterProvider } from "react-router"
import { describe, expect, it } from "vitest"

import { TrainingJobPage } from "@/features/training/training-job-page"
import { server } from "@/test/server"

const API = "http://localhost/api"
const jobId = "5ec4d9d3-8abf-4fe8-bc59-4e7ef7ab2930"
const now = "2026-12-26T03:00:00Z"

const activeJob = {
  id: jobId,
  status: "running",
  stage: "fitting",
  algorithm_id: "random_forest_classifier",
  task_type: "classification",
  matrix_format: "dense",
  attempt_count: 1,
  memory_estimate_bytes: 4096,
  memory_budget_bytes: 2684354560,
  train_rows: 175,
  generated_feature_count: 5,
  cancel_requested: false,
  error_code: null,
  result: null,
  artifact_available: false,
  artifact_size_bytes: null,
  elapsed_seconds: 8.5,
  created_at: now,
  started_at: now,
  heartbeat_at: now,
  completed_at: null,
}

function renderJobPage() {
  const router = createMemoryRouter(
    [{ path: "/training-jobs/:jobId", element: <TrainingJobPage /> }],
    { initialEntries: ["/training-jobs/" + jobId] }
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

describe("training job monitoring", () => {
  it("polls activity and requests safe-boundary cancellation", async () => {
    const user = userEvent.setup()
    let cancellationCalls = 0
    let currentJob = activeJob
    server.use(
      http.get(API + "/training-jobs/" + jobId, () =>
        HttpResponse.json(currentJob)
      ),
      http.get(API + "/training-jobs/" + jobId + "/logs", () =>
        HttpResponse.json({
          items: [
            {
              id: 1,
              stage: "fitting",
              message: "Fitting model on prepared rows.",
              created_at: now,
            },
          ],
          next_cursor: 1,
        })
      ),
      http.post(API + "/training-jobs/" + jobId + "/cancel", () => {
        cancellationCalls += 1
        currentJob = { ...currentJob, cancel_requested: true }
        return HttpResponse.json(currentJob)
      })
    )

    renderJobPage()

    expect(
      await screen.findByRole("heading", { name: "Training run" })
    ).toBeInTheDocument()
    expect(
      await screen.findByText("Fitting model on prepared rows.")
    ).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Cancel run" }))

    expect(
      await screen.findByRole("button", { name: "Cancellation requested" })
    ).toBeDisabled()
    expect(
      screen.getByText(/stop at its next safe checkpoint/)
    ).toBeInTheDocument()
    expect(cancellationCalls).toBe(1)
  })
})
