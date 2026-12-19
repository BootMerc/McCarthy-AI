import { randomUUID } from "node:crypto"
import { expect, test } from "@playwright/test"

test("@live registration, sign-in, account changes and sign-out use the real API", async ({
  page,
}) => {
  test.skip(
    process.env.MCCARTHY_LIVE_E2E !== "1",
    "Run through scripts/stack-smoke.ps1 against disposable PostgreSQL and Redis."
  )

  const email = `mccarthy-live-${randomUUID()}@example.test`
  const initialPassword = "a sufficiently long live password 2026"
  const changedPassword = "another sufficiently long live password 2026"
  const displayName = "Live Browser User"
  const updatedDisplayName = "Updated Live Browser User"

  await page.goto("/register")
  await page.getByLabel("Display name").fill(displayName)
  await page.getByLabel("Email address").fill(email)
  await page.getByLabel("Password", { exact: true }).fill(initialPassword)
  await page.getByLabel("Confirm password").fill(initialPassword)
  await page.getByRole("button", { name: "Create account" }).click()

  await expect(page).toHaveURL(/\/login\?registered=1$/)
  await expect(page.getByRole("status")).toContainText(
    "If this email address was available"
  )

  const anonymousCookie = (await page.context().cookies()).find(
    (cookie) => cookie.name === "mccarthy_session"
  )
  expect(anonymousCookie?.httpOnly).toBe(true)
  expect(anonymousCookie?.expires).toBe(-1)
  expect(await page.evaluate(() => document.cookie)).not.toContain(
    "mccarthy_session"
  )

  await page.getByLabel("Email address").fill(email)
  await page.getByLabel("Password", { exact: true }).fill(initialPassword)
  await page.getByRole("button", { name: "Sign in" }).click()
  await expect(
    page.getByRole("heading", { name: "Build something intelligent." })
  ).toBeVisible()

  const authenticatedCookie = (await page.context().cookies()).find(
    (cookie) => cookie.name === "mccarthy_session"
  )
  expect(authenticatedCookie?.httpOnly).toBe(true)
  expect(authenticatedCookie?.value).not.toBe(anonymousCookie?.value)
  expect(await page.evaluate(() => document.cookie)).not.toContain(
    "mccarthy_session"
  )

  await page.locator('summary[aria-label="Account menu"]').click()
  await page.getByRole("link", { name: "Account settings" }).click()
  await page.getByLabel("Display name").fill(updatedDisplayName)
  await page.getByRole("button", { name: "Save profile" }).click()
  await expect(page.getByRole("status")).toContainText(
    "Your display name has been updated"
  )

  await page.getByLabel("Current password").fill(initialPassword)
  await page.getByLabel("New password", { exact: true }).fill(changedPassword)
  await page.getByLabel("Confirm new password").fill(changedPassword)
  await page.getByRole("button", { name: "Change password" }).click()
  await expect(page).toHaveURL("/login?passwordChanged=1")

  await page.getByLabel("Email address").fill(email)
  await page.getByLabel("Password", { exact: true }).fill(changedPassword)
  await page.getByRole("checkbox", { name: /remember me/i }).check()
  await page.getByRole("button", { name: "Sign in" }).click()
  await expect(
    page.getByRole("heading", { name: "Build something intelligent." })
  ).toBeVisible()

  const rememberedCookie = (await page.context().cookies()).find(
    (cookie) => cookie.name === "mccarthy_session"
  )
  expect(rememberedCookie?.httpOnly).toBe(true)
  expect(rememberedCookie?.expires).toBeGreaterThan(
    Date.now() / 1000 + 13 * 24 * 60 * 60
  )

  await page.locator('summary[aria-label="Account menu"]').click()
  await page.getByRole("link", { name: "Account settings" }).click()
  await expect(page.getByLabel("Display name")).toHaveValue(updatedDisplayName)
  await page.getByRole("button", { name: "Sign out everywhere" }).click()
  await expect(page).toHaveURL("/login")
  await expect(
    page.getByRole("heading", { name: "Welcome back" })
  ).toBeVisible()
})
