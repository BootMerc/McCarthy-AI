import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { http, HttpResponse } from "msw"
import { createMemoryRouter, RouterProvider } from "react-router"
import { describe, expect, it } from "vitest"

import { ExperimentsPage } from "@/features/experiments/experiments-page"
import { server } from "@/test/server"

const API = "http://localhost/api"
const jobId = "5ec4d9d3-8abf-4fe8-bc59-4e7ef7ab2930"

describe("experiments landing page", () => {
  it("shows an empty history and keeps comparison disabled until runs exist", async () => {
    server.use(
      http.get(API + "/training-jobs", () =>
        HttpResponse.json({ items: [], total: 0, limit: 25, offset: 0 })
      )
    )
    const router = createMemoryRouter(
      [{ path: "/experiments", element: <ExperimentsPage /> }],
      { initialEntries: ["/experiments"] }
    )
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    render(
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    )

    expect(await screen.findByText("No training runs yet")).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "Compare selected" })
    ).toBeDisabled()
  })

  it("lists recent owner training runs and links to their monitoring pages", async () => {
    server.use(
      http.get(API + "/training-jobs", () =>
        HttpResponse.json({
          items: [
            {
              id: jobId,
              status: "succeeded",
              task_type: "classification",
              algorithm_id: "logistic_regression",
              matrix_format: "dense",
              artifact_available: true,
              artifact_size_bytes: 2048,
              created_at: "2026-12-26T03:00:00Z",
              started_at: "2026-12-26T03:00:05Z",
              completed_at: "2026-12-26T03:00:10Z",
            },
          ],
          total: 1,
          limit: 25,
          offset: 0,
        })
      )
    )
    const router = createMemoryRouter(
      [{ path: "/experiments", element: <ExperimentsPage /> }],
      { initialEntries: ["/experiments"] }
    )
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    render(
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    )

    expect(
      await screen.findByRole("link", { name: /Logistic Regression/ })
    ).toHaveAttribute("href", "/training-jobs/" + jobId)
    expect(
      screen.getByRole("link", { name: /Register model/ })
    ).toHaveAttribute("href", `/models?registerRun=${jobId}`)
    expect(screen.getByText("Artifact saved")).toBeInTheDocument()
    expect(screen.getByText("succeeded")).toBeInTheDocument()
  })

  it("supports keyboard selection of up to four successful runs and explains incompatible selections", async () => {
    const user = userEvent.setup()
    const jobs = [
      "logistic_regression",
      "random_forest",
      "gradient_boosting",
      "decision_tree",
      "support_vector_machine",
      "knn",
    ].map((algorithm_id, index) => ({
      id: `5ec4d9d3-8abf-4fe8-bc59-4e7ef7ab29${String(index).padStart(2, "0")}`,
      status: index === 5 ? "running" : "succeeded",
      task_type: "classification",
      algorithm_id,
      matrix_format: "dense",
      artifact_available: true,
      artifact_size_bytes: 2048,
      created_at: "2026-12-26T03:00:00Z",
      started_at: "2026-12-26T03:00:05Z",
      completed_at: index === 5 ? null : "2026-12-26T03:00:10Z",
    }))
    let comparisonPayload: { job_ids: string[] } | undefined
    server.use(
      http.get(API + "/training-jobs", () =>
        HttpResponse.json({
          items: jobs,
          total: jobs.length,
          limit: 25,
          offset: 0,
        })
      ),
      http.post(API + "/training-jobs/compare", async ({ request }) => {
        comparisonPayload = (await request.json()) as { job_ids: string[] }
        return HttpResponse.json(
          {
            error: {
              code: "comparison_context_mismatch",
              message:
                "The selected runs do not share the same evaluation context: dataset version.",
              remedies: ["Select runs with the same dataset version."],
              request_id: "test-request",
            },
          },
          { status: 422 }
        )
      })
    )

    const router = createMemoryRouter(
      [{ path: "/experiments", element: <ExperimentsPage /> }],
      { initialEntries: ["/experiments"] }
    )
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    render(
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    )

    const compareButton = await screen.findByRole("button", {
      name: "Compare selected",
    })
    expect(compareButton).toBeDisabled()

    const first = await screen.findByRole("checkbox", {
      name: /Select Logistic Regression run created .* for comparison/,
    })
    first.focus()
    await user.keyboard(" ")
    expect(first).toBeChecked()
    await user.click(
      screen.getByRole("checkbox", {
        name: /Select Random Forest run created .* for comparison/,
      })
    )
    await user.click(
      screen.getByRole("checkbox", {
        name: /Select Gradient Boosting run created .* for comparison/,
      })
    )
    await user.click(
      screen.getByRole("checkbox", {
        name: /Select Decision Tree run created .* for comparison/,
      })
    )

    expect(compareButton).toBeEnabled()
    expect(
      screen.getByRole("checkbox", {
        name: /Select Support Vector Machine run created .* for comparison/,
      })
    ).toBeDisabled()
    expect(
      screen.getByRole("checkbox", {
        name: /Select Knn run created .* for comparison/,
      })
    ).toBeDisabled()

    await user.click(compareButton)
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /same dataset version with the same target and split settings/i
    )
    expect(comparisonPayload?.job_ids).toEqual(
      jobs.slice(0, 4).map((job) => job.id)
    )
  })
})
