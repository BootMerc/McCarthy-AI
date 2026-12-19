import { expect, test, type Page } from "@playwright/test"

const userRecord = {
  id: "5018eb87-a823-4f44-a37b-36e27ac79862",
  email: "member@example.test",
  display_name: "Workspace Member",
  created_at: "2026-12-18T10:00:00Z",
}

const validPassword = "a sufficiently long password"
const registrationMessage =
  "If this email address was available, account setup is complete. Continue to sign in."

async function installMockAuthApi(page: Page) {
  let authenticated = false
  let csrfToken = ""
  let csrfSequence = 0
  let sessionSequence = 0
  let password = validPassword
  let user = { ...userRecord }

  await page.route("**/api/**", async (route) => {
    const request = route.request()
    const pathname = new URL(request.url()).pathname
    const method = request.method()
    const headers = request.headers()

    if (!pathname.startsWith("/api/")) {
      await route.continue()
      return
    }

    if (pathname === "/api/health/ready" && method === "GET") {
      await route.fulfill({ status: 200, json: { status: "ready" } })
      return
    }

    if (pathname === "/api/auth/csrf" && method === "GET") {
      csrfToken = `csrf-${++csrfSequence}`
      const cookie = headers.cookie ?? ""
      const responseHeaders = cookie.includes("mccarthy_session=")
        ? undefined
        : {
            "set-cookie": `mccarthy_session=anonymous-${sessionSequence + 1}; HttpOnly; Path=/; SameSite=Lax`,
          }
      await route.fulfill({
        status: 200,
        ...(responseHeaders ? { headers: responseHeaders } : {}),
        json: { csrf_token: csrfToken },
      })
      return
    }

    if (pathname === "/api/auth/me" && method === "GET") {
      await route.fulfill(
        authenticated
          ? { status: 200, json: user }
          : {
              status: 401,
              json: {
                error: {
                  code: "unauthorized",
                  message: "Authentication is required.",
                  remedies: [],
                  request_id: "playwright-mock",
                },
              },
            }
      )
      return
    }

    if (pathname === "/api/auth/register" && method === "POST") {
      expect(headers["x-csrf-token"]).toBe(csrfToken)
      await route.fulfill({
        status: 200,
        json: { message: registrationMessage },
      })
      return
    }

    if (pathname === "/api/auth/login" && method === "POST") {
      expect(headers["x-csrf-token"]).toBe(csrfToken)
      const payload = request.postDataJSON() as {
        email: string
        password: string
        remember_me: boolean
      }
      if (payload.password !== password || payload.email !== user.email) {
        await route.fulfill({
          status: 401,
          json: {
            error: {
              code: "invalid_credentials",
              message: "Email or password is incorrect.",
              remedies: [],
              request_id: "playwright-mock",
            },
          },
        })
        return
      }

      authenticated = true
      sessionSequence += 1
      const persistence = payload.remember_me ? "; Max-Age=1296000" : ""
      await route.fulfill({
        status: 200,
        headers: {
          "set-cookie": `mccarthy_session=authenticated-${sessionSequence}; HttpOnly; Path=/; SameSite=Lax${persistence}`,
        },
        json: user,
      })
      return
    }

    if (pathname === "/api/auth/profile" && method === "PATCH") {
      expect(headers["x-csrf-token"]).toBe(csrfToken)
      const payload = request.postDataJSON() as { display_name: string }
      user = { ...user, display_name: payload.display_name }
      await route.fulfill({ status: 200, json: user })
      return
    }

    if (pathname === "/api/auth/password" && method === "PATCH") {
      expect(headers["x-csrf-token"]).toBe(csrfToken)
      const payload = request.postDataJSON() as {
        current_password: string
        new_password: string
      }
      if (payload.current_password !== password) {
        await route.fulfill({
          status: 400,
          json: {
            error: {
              code: "current_password_invalid",
              message: "The current password is incorrect.",
              remedies: [],
              request_id: "playwright-mock",
            },
          },
        })
        return
      }

      password = payload.new_password
      authenticated = false
      await page.context().clearCookies({ name: "mccarthy_session" })
      await route.fulfill({
        status: 200,
        headers: {
          "set-cookie":
            "mccarthy_session=; Max-Age=0; HttpOnly; Path=/; SameSite=Lax",
        },
        json: {
          message: "Password changed. All sessions have been signed out.",
        },
      })
      return
    }

    if (
      (pathname === "/api/auth/logout" ||
        pathname === "/api/auth/logout-all") &&
      method === "POST"
    ) {
      expect(headers["x-csrf-token"]).toBe(csrfToken)
      authenticated = false
      await page.context().clearCookies({ name: "mccarthy_session" })
      await route.fulfill({
        status: 200,
        headers: {
          "set-cookie":
            "mccarthy_session=; Max-Age=0; HttpOnly; Path=/; SameSite=Lax",
        },
        json:
          pathname === "/api/auth/logout-all"
            ? {
                message: "All sessions have been signed out.",
                sessions_revoked: 2,
              }
            : { message: "You have been signed out." },
      })
      return
    }

    await route.fulfill({ status: 404, json: { detail: "Not found" } })
  })
}

async function signIn(page: Page, rememberMe = false) {
  await page.goto("/")
  await expect(page).toHaveURL(/\/login\?returnTo=%2F$/)
  await page.getByLabel("Email address").fill(userRecord.email)
  await page.getByLabel("Password", { exact: true }).fill(validPassword)
  if (rememberMe) {
    await page.getByRole("checkbox", { name: /remember me/i }).check()
  }
  await page.getByRole("button", { name: "Sign in" }).click()
  await expect(
    page.getByRole("heading", { name: "Build something intelligent." })
  ).toBeVisible()
}

test("registration gives the same generic result for repeated email submissions", async ({
  page,
}) => {
  await installMockAuthApi(page)
  await page.goto("/register")

  for (let attempt = 0; attempt < 2; attempt += 1) {
    await page.getByLabel("Display name").fill("Workspace Member")
    await page.getByLabel("Email address").fill(userRecord.email)
    await page.getByLabel("Password", { exact: true }).fill(validPassword)
    await page.getByLabel("Confirm password").fill(validPassword)
    await page.getByRole("button", { name: "Create account" }).click()
    await expect(page).toHaveURL(/\/login\?registered=1$/)
    await expect(page.getByRole("status")).toContainText(registrationMessage)
    if (attempt === 0) {
      await page.getByRole("link", { name: "Create an account" }).click()
    }
  }

  await page.getByLabel("Email address").fill(userRecord.email)
  await page.getByLabel("Password", { exact: true }).fill(validPassword)
  await page.getByRole("button", { name: "Sign in" }).click()
  await expect(
    page.getByRole("heading", { name: "Build something intelligent." })
  ).toBeVisible()
})

test("normal sign-in stores an HttpOnly cookie and sign-out rotates to an anonymous cookie", async ({
  page,
}) => {
  await installMockAuthApi(page)
  await signIn(page)

  const sessionCookie = (await page.context().cookies()).find(
    (cookie) => cookie.name === "mccarthy_session"
  )
  expect(sessionCookie?.httpOnly).toBe(true)
  expect(sessionCookie?.expires).toBe(-1)
  expect(await page.evaluate(() => document.cookie)).not.toContain(
    "mccarthy_session"
  )

  await page.locator('summary[aria-label="Account menu"]').click()
  await page.getByRole("button", { name: "Sign out", exact: true }).click()
  await expect(page).toHaveURL("/login")
  await expect(
    page.getByRole("heading", { name: "Welcome back" })
  ).toBeVisible()
  const anonymousCookie = (await page.context().cookies()).find(
    (cookie) => cookie.name === "mccarthy_session"
  )
  expect(anonymousCookie).toBeDefined()
  expect(anonymousCookie?.value).not.toBe(sessionCookie?.value)
  expect(await page.evaluate(() => document.cookie)).not.toContain(
    "mccarthy_session"
  )
})

test("Remember me stores a persistent HttpOnly session cookie", async ({
  page,
}) => {
  await installMockAuthApi(page)
  await signIn(page, true)

  const sessionCookie = (await page.context().cookies()).find(
    (cookie) => cookie.name === "mccarthy_session"
  )
  expect(sessionCookie?.httpOnly).toBe(true)
  expect(sessionCookie?.expires).toBeGreaterThan(
    Date.now() / 1000 + 13 * 24 * 60 * 60
  )
  expect(await page.evaluate(() => document.cookie)).not.toContain(
    "mccarthy_session"
  )
})

test("password change requires a new sign-in", async ({ page }) => {
  await installMockAuthApi(page)
  await signIn(page)

  await page.locator('summary[aria-label="Account menu"]').click()
  await page.getByRole("link", { name: "Account settings" }).click()
  await page.getByLabel("Current password").fill(validPassword)
  await page
    .getByLabel("New password", { exact: true })
    .fill("a different sufficiently long password")
  await page
    .getByLabel("Confirm new password")
    .fill("a different sufficiently long password")
  await page.getByRole("button", { name: "Change password" }).click()

  await expect(page).toHaveURL("/login?passwordChanged=1")
  await expect(page.getByRole("status")).toContainText(
    "Your password has been changed"
  )
  const anonymousCookie = (await page.context().cookies()).find(
    (cookie) => cookie.name === "mccarthy_session"
  )
  expect(anonymousCookie).toBeDefined()
  expect(anonymousCookie?.value).toMatch(/^anonymous-/)

  await page.getByLabel("Email address").fill(userRecord.email)
  await page
    .getByLabel("Password", { exact: true })
    .fill("a different sufficiently long password")
  await page.getByRole("button", { name: "Sign in" }).click()
  await expect(
    page.getByRole("heading", { name: "Build something intelligent." })
  ).toBeVisible()
})

test("profile changes update the displayed account name", async ({ page }) => {
  await installMockAuthApi(page)
  await signIn(page)

  await page.locator('summary[aria-label="Account menu"]').click()
  await page.getByRole("link", { name: "Account settings" }).click()
  await page.getByLabel("Display name").fill("Updated Workspace Name")
  await page.getByRole("button", { name: "Save profile" }).click()
  await expect(page.getByRole("status")).toContainText(
    "Your display name has been updated"
  )
})

test("sign out everywhere clears the browser session", async ({ page }) => {
  await installMockAuthApi(page)
  await signIn(page)
  const authenticatedCookie = (await page.context().cookies()).find(
    (cookie) => cookie.name === "mccarthy_session"
  )

  await page.locator('summary[aria-label="Account menu"]').click()
  await page.getByRole("link", { name: "Account settings" }).click()
  await page.getByRole("button", { name: "Sign out everywhere" }).click()

  await expect(page).toHaveURL("/login")
  await expect(
    page.getByRole("heading", { name: "Welcome back" })
  ).toBeVisible()
  const anonymousCookie = (await page.context().cookies()).find(
    (cookie) => cookie.name === "mccarthy_session"
  )
  expect(anonymousCookie).toBeDefined()
  expect(anonymousCookie?.value).not.toBe(authenticatedCookie?.value)
})

test("session expiry returns to sign-in with a session-ended notice", async ({
  page,
}) => {
  await installMockAuthApi(page)
  await signIn(page)

  await page.evaluate(() => {
    window.dispatchEvent(new Event("mccarthy:session-expired"))
  })
  await expect(page).toHaveURL(/\/login\?returnTo=%2F&expired=1$/)
  await expect(page.getByRole("status")).toContainText("Your session has ended")
})

test("an external post-login destination is rejected", async ({ page }) => {
  await installMockAuthApi(page)
  await page.goto("/login?returnTo=https%3A%2F%2Fexternal.invalid%2Fpath")
  await page.getByLabel("Email address").fill(userRecord.email)
  await page.getByLabel("Password", { exact: true }).fill(validPassword)
  await page.getByRole("button", { name: "Sign in" }).click()

  await expect(
    page.getByRole("heading", { name: "Build something intelligent." })
  ).toBeVisible()
  await expect(page).toHaveURL("/")
})
