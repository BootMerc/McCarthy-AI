import { http, HttpResponse } from "msw"
import { expect, it } from "vitest"
import { MemoryRouter } from "react-router"

import { ApiStatus } from "@/components/layout/api-status"
import { DashboardPage } from "@/features/dashboard/dashboard-page"
import { createApiClient } from "@/lib/api/client"
import { renderWithProviders } from "@/test/render-with-providers"
import { server } from "@/test/server"

it("renders the workspace overview without inventing dataset metrics", () => {
  const { getByRole, getAllByText, getByText } = renderWithProviders(
    <MemoryRouter>
      <DashboardPage />
    </MemoryRouter>
  )

  expect(
    getByRole("heading", { name: "Build something intelligent." })
  ).toBeInTheDocument()
  expect(getAllByText("—")).toHaveLength(3)
  expect(getByText("Start with a dataset")).toBeInTheDocument()
  expect(getByRole("link", { name: "Create New Project" })).toHaveAttribute(
    "href",
    "/experiments/new"
  )
})

it("shows API health from the typed backend response", async () => {
  server.use(
    http.get("http://localhost/api/health/ready", () =>
      HttpResponse.json({ status: "ready" })
    )
  )

  const { findByText } = renderWithProviders(
    <ApiStatus client={createApiClient("http://localhost/api")} />
  )

  expect(await findByText("API connected")).toBeInTheDocument()
})
