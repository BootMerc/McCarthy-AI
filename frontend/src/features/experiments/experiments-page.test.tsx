import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { createMemoryRouter, RouterProvider } from "react-router"
import { describe, expect, it } from "vitest"

import { ExperimentsPage } from "@/features/experiments/experiments-page"
import { server } from "@/test/server"

const API = "http://localhost/api"
const jobId = "5ec4d9d3-8abf-4fe8-bc59-4e7ef7ab2930"

describe("experiments landing page", () => {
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
    expect(screen.getByText("Artifact saved")).toBeInTheDocument()
    expect(screen.getByText("succeeded")).toBeInTheDocument()
  })
})
