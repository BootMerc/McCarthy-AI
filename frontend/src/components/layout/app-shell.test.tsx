import { fireEvent } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { afterEach, expect, it } from "vitest"
import { MemoryRouter, Route, Routes } from "react-router"

import { AppShell } from "@/components/layout/app-shell"
import { clearCsrfToken } from "@/lib/api/csrf-token"
import { renderWithProviders } from "@/test/render-with-providers"
import { server } from "@/test/server"

const API = "http://localhost/api"

afterEach(() => clearCsrfToken())

it("shows live resource totals inside the existing application sidebar", async () => {
  clearCsrfToken()
  server.use(
    http.get(`${API}/auth/csrf`, () =>
      HttpResponse.json({ csrf_token: "overview-sidebar-csrf" })
    ),
    http.get(`${API}/auth/me`, () =>
      HttpResponse.json({
        id: "5018eb87-a823-4f44-a37b-36e27ac79862",
        email: "member@example.test",
        display_name: "Workspace Member",
        created_at: "2026-12-18T10:00:00Z",
      })
    ),
    http.get(`${API}/datasets`, () =>
      HttpResponse.json({ items: [], total: 4, limit: 25, offset: 0 })
    ),
    http.get(`${API}/training-jobs`, () =>
      HttpResponse.json({ items: [], total: 6, limit: 25, offset: 0 })
    ),
    http.get(`${API}/models`, () =>
      HttpResponse.json({ items: [], total: 2, limit: 50, offset: 0 })
    ),
    http.get(`${API}/deployments`, () =>
      HttpResponse.json({ items: [], total: 1, limit: 25, offset: 0 })
    )
  )

  const { findByLabelText, getByRole } = renderWithProviders(
    <MemoryRouter initialEntries={["/"]}>
      <Routes>
        <Route path="/" element={<AppShell />}>
          <Route index element={<p>Overview content</p>} />
        </Route>
      </Routes>
    </MemoryRouter>
  )

  const sidebar = getByRole("complementary", {
    name: "Application sidebar",
  })
  fireEvent.mouseEnter(sidebar)

  expect(await findByLabelText("4 datasets")).toBeInTheDocument()
  expect(await findByLabelText("6 experiments")).toBeInTheDocument()
  expect(await findByLabelText("2 models")).toBeInTheDocument()
  expect(await findByLabelText("1 deployment")).toBeInTheDocument()
})
