import { expect, test } from "@playwright/test"

test("workspace shell and primary navigation load", async ({ page }) => {
  await page.route("**/api/**", async (route) => {
    const pathname = new URL(route.request().url()).pathname

    if (!pathname.startsWith("/api/")) {
      await route.continue()
      return
    }

    if (pathname === "/api/auth/csrf") {
      await route.fulfill({
        status: 200,
        headers: {
          "set-cookie":
            "mccarthy_session=mock-auth-session; HttpOnly; Path=/; SameSite=Lax",
        },
        json: { csrf_token: "mock-csrf-token" },
      })
      return
    }

    if (pathname === "/api/auth/me") {
      await route.fulfill({
        status: 200,
        json: {
          id: "5018eb87-a823-4f44-a37b-36e27ac79862",
          email: "member@example.test",
          display_name: "Workspace Member",
          created_at: "2026-12-18T10:00:00Z",
        },
      })
      return
    }

    if (pathname === "/api/health/ready") {
      await route.fulfill({ status: 200, json: { status: "ready" } })
      return
    }

    await route.fulfill({ status: 404, json: { detail: "Not found" } })
  })

  await page.goto("/")

  await expect(
    page.getByRole("heading", { name: "Build something intelligent." })
  ).toBeVisible()
  await expect(
    page.getByRole("navigation", { name: "Main navigation" })
  ).toBeVisible()
  await expect(page.getByRole("link", { name: "Datasets" })).toHaveAttribute(
    "title",
    "Datasets — Upload, inspect and manage data used in your experiments."
  )

  await page.getByRole("button", { name: "Collapse sidebar" }).click()
  await expect(
    page.getByRole("button", { name: "Expand sidebar" })
  ).toBeVisible()
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("link", { name: "Datasets" })
  ).toBeVisible()

  await page.reload()
  await expect(
    page.getByRole("button", { name: "Expand sidebar" })
  ).toBeVisible()

  await page.locator('summary[aria-label="System status"]').click()
  await expect(
    page.getByText("Live connection to the McCarthy AI backend.")
  ).toBeVisible()

  await page.getByRole("link", { name: "Datasets" }).click()
  const datasetsHeading = page
    .getByRole("main")
    .getByRole("heading", { name: "Datasets", exact: true })
  await expect(datasetsHeading).toBeVisible()
  await expect(datasetsHeading).toHaveAttribute(
    "title",
    "Upload, inspect, and manage the datasets used in your experiments."
  )
  await expect(page.getByText("This area is not implemented yet")).toBeVisible()
})
