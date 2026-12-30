import { expect, test } from "@playwright/test"

const datasetId = "c2877aac-8309-48b8-aad1-26ad77c619cf"
const versionId = "92d63f0a-219c-44f7-8b2a-1f89ed4a36c8"
const createdAt = "2026-12-20T12:00:00Z"
const dataset = {
  id: datasetId,
  name: "Cohort data",
  created_at: createdAt,
  updated_at: createdAt,
  version_count: 1,
  latest_version_number: 1,
}
const queuedVersion = {
  id: versionId,
  version_number: 1,
  original_filename: "cohort.csv",
  source_format: "csv",
  raw_size_bytes: 42,
  parquet_size_bytes: null,
  status: "queued",
  row_count: null,
  column_count: null,
  profile: null,
  error_code: null,
  created_at: createdAt,
  completed_at: null,
}

test("workspace shell and dataset upload flow load", async ({ page }) => {
  let uploadRequestSeen = false

  await page.route("**/api/**", async (route) => {
    const request = route.request()
    const pathname = new URL(request.url()).pathname
    const method = request.method()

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

    if (pathname === "/api/system/limits" && method === "GET") {
      await route.fulfill({
        status: 200,
        json: {
          max_upload_bytes: 50 * 1024 * 1024,
          max_dataset_rows: 1_000_000,
          max_dataset_columns: 1_000,
          max_queued_ingest_jobs: 20,
          storage_quota_bytes: 2 * 1024 * 1024 * 1024,
          storage_used_bytes: 0,
          storage_remaining_bytes: 2 * 1024 * 1024 * 1024,
        },
      })
      return
    }

    if (pathname === "/api/datasets" && method === "GET") {
      await route.fulfill({
        status: 200,
        json: { items: [], total: 0, limit: 25, offset: 0 },
      })
      return
    }

    if (pathname === "/api/datasets" && method === "POST") {
      expect(request.headers()["x-csrf-token"]).toBe("mock-csrf-token")
      const body = request.postData() ?? ""
      expect(body).toContain("Cohort data")
      expect(body).toContain("cohort.csv")
      uploadRequestSeen = true
      await route.fulfill({
        status: 201,
        json: {
          dataset,
          version: queuedVersion,
          message: "Dataset upload saved.",
        },
      })
      return
    }

    if (pathname === `/api/datasets/${datasetId}` && method === "GET") {
      await route.fulfill({
        status: 200,
        json: {
          id: datasetId,
          name: dataset.name,
          created_at: createdAt,
          updated_at: createdAt,
          versions: [queuedVersion],
        },
      })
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

  const sidebar = page.getByRole("complementary")
  await expect(sidebar).toHaveCSS("width", "72px")
  await sidebar.hover({ position: { x: 24, y: 32 } })
  await expect(sidebar).toHaveCSS("width", "256px")
  await expect(page.getByRole("main").locator("xpath=..")).toHaveCSS(
    "padding-left",
    "256px"
  )
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByText("Workspace")
  ).toBeVisible()
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("link", { name: "Datasets" })
  ).toBeVisible()

  await page.mouse.move(800, 300)
  await expect(sidebar).toHaveCSS("width", "72px")

  await page.reload()
  await expect(page.getByRole("complementary")).toHaveCSS("width", "72px")

  await page.locator('summary[aria-label="Account menu"]').click()
  await expect(
    page.getByRole("link", { name: "Account settings" })
  ).toBeVisible()
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible()
  await page.locator('summary[aria-label="Account menu"]').click()

  await page.getByRole("link", { name: "Datasets" }).click()
  const datasetsHeading = page
    .getByRole("main")
    .getByRole("heading", { name: "Datasets", exact: true })
  await expect(datasetsHeading).toBeVisible()
  await expect(datasetsHeading).toHaveAttribute(
    "title",
    "Upload, inspect, and manage the datasets used in your experiments."
  )
  await expect(page.getByText("No datasets yet")).toBeVisible()

  await page.getByLabel("Dataset name").fill("Cohort data")
  await page.getByLabel("Choose a dataset file").setInputFiles({
    name: "cohort.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("customer_id,amount\n001234,10\n"),
  })
  await expect(page.getByText("cohort.csv")).toBeVisible()
  await page.getByRole("button", { name: "Upload dataset" }).click()
  await expect(page.getByText("Waiting for an ingestion worker.")).toBeVisible()
  expect(uploadRequestSeen).toBe(true)
})
