import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { http, HttpResponse } from "msw"
import { createMemoryRouter, RouterProvider, useLocation } from "react-router"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import { LoginPage } from "@/features/auth/login-page"
import { RegisterPage } from "@/features/auth/register-page"
import { RequireAuth, safeReturnPath } from "@/features/auth/auth-session"
import { apiClient } from "@/lib/api/client"
import { clearCsrfToken } from "@/lib/api/csrf-token"
import { server } from "@/test/server"

const API = "http://localhost/api"
const userRecord = {
  id: "5018eb87-a823-4f44-a37b-36e27ac79862",
  email: "member@example.test",
  display_name: "Workspace Member",
  created_at: "2026-12-18T10:00:00Z",
}

function renderRoutes(initialPath: string, guardRedirect = false) {
  const router = createMemoryRouter(
    [
      {
        path: "/login",
        element: guardRedirect ? <GuardLoginLocation /> : <LoginPage />,
      },
      { path: "/register", element: <RegisterPage /> },
      { path: "/datasets", element: <p>Private datasets route</p> },
      {
        path: "/guarded",
        element: <RequireAuth />,
        children: [
          { path: "datasets", element: <p>Guarded datasets route</p> },
        ],
      },
      {
        path: "/guard-login",
        element: <GuardLoginLocation />,
      },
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

function GuardLoginLocation() {
  const location = useLocation()
  return <p>Redirected to sign in: {location.search}</p>
}

describe("authentication screens", () => {
  beforeEach(() => clearCsrfToken())
  afterEach(() => clearCsrfToken())

  it("submits the remembered sign-in choice and returns to the requested internal route", async () => {
    const user = userEvent.setup()
    let loginBody: Record<string, unknown> | undefined
    let loginCsrf: string | null = null
    let csrfCalls = 0

    server.use(
      http.get(`${API}/auth/csrf`, () => {
        csrfCalls += 1
        return HttpResponse.json({ csrf_token: `csrf-${csrfCalls}` })
      }),
      http.post(`${API}/auth/login`, async ({ request }) => {
        loginBody = (await request.json()) as Record<string, unknown>
        loginCsrf = request.headers.get("X-CSRF-Token")
        return HttpResponse.json(userRecord)
      })
    )

    renderRoutes("/login?returnTo=%2Fdatasets")
    await user.type(
      screen.getByLabelText("Email address"),
      " MEMBER@EXAMPLE.TEST "
    )
    await user.type(
      screen.getByLabelText("Password"),
      "correct horse battery staple"
    )
    await user.click(screen.getByRole("checkbox", { name: /remember me/i }))
    await user.click(screen.getByRole("button", { name: "Sign in" }))

    expect(
      await screen.findByText("Private datasets route")
    ).toBeInTheDocument()
    expect(loginBody).toEqual({
      email: "member@example.test",
      password: "correct horse battery staple",
      remember_me: true,
    })
    expect(loginCsrf).toBe("csrf-1")
    expect(csrfCalls).toBe(2)
    expect(window.localStorage.length).toBe(0)
  })

  it("keeps the registration outcome generic and does not sign the user in", async () => {
    const user = userEvent.setup()
    let registrationBody: Record<string, unknown> | undefined
    let loginRequests = 0

    server.use(
      http.get(`${API}/auth/csrf`, () =>
        HttpResponse.json({ csrf_token: "csrf-register" })
      ),
      http.post(`${API}/auth/register`, async ({ request }) => {
        registrationBody = (await request.json()) as Record<string, unknown>
        return HttpResponse.json({
          message:
            "If this email address was available, account setup is complete. Continue to sign in.",
        })
      }),
      http.post(`${API}/auth/login`, () => {
        loginRequests += 1
        return HttpResponse.json(userRecord)
      })
    )

    renderRoutes("/register")
    await user.type(screen.getByLabelText("Display name"), "Workspace Member")
    await user.type(
      screen.getByLabelText("Email address"),
      "MEMBER@example.test"
    )
    await user.type(
      screen.getByLabelText("Password"),
      "a sufficiently long password"
    )
    await user.type(
      screen.getByLabelText("Confirm password"),
      "a sufficiently long password"
    )
    await user.click(screen.getByRole("button", { name: "Create account" }))

    expect(
      await screen.findByText(
        "If this email address was available, account setup is complete. Continue to sign in."
      )
    ).toBeInTheDocument()
    expect(registrationBody).toEqual({
      email: "member@example.test",
      display_name: "Workspace Member",
      password: "a sufficiently long password",
    })
    expect(loginRequests).toBe(0)
  })

  it("shows the API's generic credential error on failed sign-in", async () => {
    const user = userEvent.setup()
    server.use(
      http.get(`${API}/auth/csrf`, () =>
        HttpResponse.json({ csrf_token: "csrf-login-error" })
      ),
      http.post(`${API}/auth/login`, () =>
        HttpResponse.json(
          {
            error: {
              code: "invalid_credentials",
              message: "Email or password is incorrect.",
              remedies: [],
              request_id: "test-request",
            },
          },
          { status: 401 }
        )
      )
    )

    renderRoutes("/login")
    await user.type(
      screen.getByLabelText("Email address"),
      "member@example.test"
    )
    await user.type(screen.getByLabelText("Password"), "incorrect password")
    await user.click(screen.getByRole("button", { name: "Sign in" }))

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Email or password is incorrect."
    )
  })

  it("validates password length and confirmation before making a registration request", async () => {
    const user = userEvent.setup()
    let registrationRequests = 0
    server.use(
      http.post(`${API}/auth/register`, () => {
        registrationRequests += 1
        return HttpResponse.json({ message: "ok" })
      })
    )

    renderRoutes("/register")
    await user.type(screen.getByLabelText("Display name"), "Valid Name")
    await user.type(
      screen.getByLabelText("Email address"),
      "member@example.test"
    )
    await user.type(screen.getByLabelText("Password"), "too short")
    await user.type(screen.getByLabelText("Confirm password"), "too short")
    await user.click(screen.getByRole("button", { name: "Create account" }))

    expect(screen.getByRole("status")).toHaveTextContent("15 to 128 characters")
    expect(registrationRequests).toBe(0)
  })

  it("refreshes a stale CSRF token but does not replay the sign-in request", async () => {
    const user = userEvent.setup()
    let csrfCalls = 0
    let loginRequests = 0
    const csrfHeaders: Array<string | null> = []

    server.use(
      http.get(`${API}/auth/csrf`, () => {
        csrfCalls += 1
        return HttpResponse.json({ csrf_token: `csrf-${csrfCalls}` })
      }),
      http.post(`${API}/auth/login`, ({ request }) => {
        loginRequests += 1
        csrfHeaders.push(request.headers.get("X-CSRF-Token"))
        if (loginRequests === 1) {
          return HttpResponse.json(
            {
              error: {
                code: "csrf_invalid",
                message: "The CSRF token is missing or invalid.",
                remedies: [],
                request_id: "test-request",
              },
            },
            { status: 403 }
          )
        }
        return HttpResponse.json(userRecord)
      })
    )

    renderRoutes("/login?returnTo=%2Fdatasets")
    await user.type(
      screen.getByLabelText("Email address"),
      "member@example.test"
    )
    await user.type(
      screen.getByLabelText("Password"),
      "a valid password for testing"
    )
    await user.click(screen.getByRole("button", { name: "Sign in" }))

    expect(
      await screen.findByText(
        "Your security token was refreshed. Submit the form again to retry."
      )
    ).toBeInTheDocument()
    expect(loginRequests).toBe(1)
    expect(csrfCalls).toBe(2)

    await user.click(screen.getByRole("button", { name: "Sign in" }))
    expect(
      await screen.findByText("Private datasets route")
    ).toBeInTheDocument()
    await waitFor(() => expect(loginRequests).toBe(2))
    expect(csrfHeaders).toEqual(["csrf-1", "csrf-2"])
  })

  it("redirects an unauthenticated route to sign-in with a safe internal return path", async () => {
    server.use(
      http.get(`${API}/auth/csrf`, () =>
        HttpResponse.json({ csrf_token: "csrf-anon" })
      ),
      http.get(`${API}/auth/me`, () =>
        HttpResponse.json(
          {
            error: {
              code: "unauthorized",
              message: "Authentication is required.",
              remedies: [],
              request_id: "test-request",
            },
          },
          { status: 401 }
        )
      )
    )

    renderRoutes("/guarded/datasets", true)
    expect(
      await screen.findByText(
        "Redirected to sign in: ?returnTo=%2Fguarded%2Fdatasets"
      )
    ).toBeInTheDocument()
  })

  it("dispatches a session-expired event when a protected API request returns 401", async () => {
    let expiryEvents = 0
    const handleExpiry = () => {
      expiryEvents += 1
    }
    window.addEventListener("mccarthy:session-expired", handleExpiry)
    server.use(
      http.post(`${API}/auth/logout`, () =>
        HttpResponse.json(
          {
            error: {
              code: "unauthorized",
              message: "Authentication is required.",
              remedies: [],
              request_id: "test-request",
            },
          },
          { status: 401 }
        )
      )
    )

    const result = await apiClient.POST("/auth/logout")
    window.removeEventListener("mccarthy:session-expired", handleExpiry)

    expect(result.response.status).toBe(401)
    expect(expiryEvents).toBe(1)
  })
})

describe("safe post-login destinations", () => {
  it("accepts internal paths and rejects external or ambiguous destinations", () => {
    expect(safeReturnPath("/datasets?sort=recent#table")).toBe(
      "/datasets?sort=recent#table"
    )
    expect(safeReturnPath("//example.com/path")).toBe("/")
    expect(safeReturnPath("https://example.com/path")).toBe("/")
    expect(safeReturnPath("/\\example.com/path")).toBe("/")
    expect(safeReturnPath("/login")).toBe("/")
  })
})
