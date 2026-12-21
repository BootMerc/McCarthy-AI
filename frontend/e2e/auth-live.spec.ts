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

  // Continue through the real browser, API, PostgreSQL, Redis and ingest worker.
  const datasetName = "Live cohort data"
  await page.getByRole("link", { name: "Datasets" }).click()
  await expect(
    page.getByRole("heading", { name: "Datasets", level: 2 })
  ).toBeVisible()
  await page.getByLabel("Dataset name").fill(datasetName)
  await page.getByLabel("Choose a dataset file").setInputFiles({
    name: "cohort-live.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("customer_id,amount\n001234,10\n000777,20\n"),
  })
  await page.getByRole("button", { name: "Upload dataset" }).click()
  await expect(page).toHaveURL(/\/datasets\/[0-9a-f-]{36}$/)
  await expect(page.getByRole("heading", { name: datasetName })).toBeVisible()
  await expect(
    page.getByRole("button", { name: /Version 1 Ready/ })
  ).toBeVisible({ timeout: 120_000 })
  await expect(page.getByText("Data preview", { exact: true })).toBeVisible()
  await expect(
    page.getByRole("cell", { name: "001234", exact: true })
  ).toBeVisible()
  await expect(
    page.getByRole("cell", { name: "10", exact: true })
  ).toBeVisible()
  await expect(page.getByText("Column profile", { exact: true })).toBeVisible()

  await page.getByRole("link", { name: "Back to datasets" }).click()
  await expect(page.getByText(datasetName, { exact: true })).toBeVisible()
  await page.getByRole("button", { name: "View" }).click()
  await expect(page.getByRole("heading", { name: datasetName })).toBeVisible()
  await page.getByRole("button", { name: "Delete dataset" }).click()
  const deletionDialog = page.getByRole("dialog")
  await expect(
    deletionDialog.getByRole("heading", { name: "Review dataset deletion" })
  ).toBeVisible()
  await expect(deletionDialog.getByText("cohort-live.csv")).toBeVisible()
  await deletionDialog
    .getByLabel(
      "I understand this permanently deletes this dataset and all of its versions."
    )
    .check()
  await deletionDialog
    .getByRole("button", { name: "Permanently delete dataset" })
    .click()
  await expect(page).toHaveURL(/\/datasets$/)
  await expect(page.getByText("No datasets yet")).toBeVisible({
    timeout: 30_000,
  })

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
