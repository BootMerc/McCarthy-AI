import { expect, test } from "@playwright/test"

const firstId = "11111111-1111-4111-8111-111111111111"
const secondId = "22222222-2222-4222-8222-222222222222"

const comparison = {
  primary_partition: "test",
  context: {
    dataset_id: "33333333-3333-4333-8333-333333333333",
    dataset_name: "Retail outcomes",
    dataset_version_id: "44444444-4444-4444-8444-444444444444",
    task_type: "classification",
    target_column: "converted",
    train_percent: 70,
    validation_percent: 0,
    test_percent: 30,
    random_seed: 42,
    stratify: true,
    remove_duplicates: false,
    drop_rows_columns: [],
  },
  runs: [
    {
      id: firstId,
      created_at: "2026-12-26T03:00:00Z",
      completed_at: "2026-12-26T03:00:10Z",
      algorithm_id: "logistic_regression",
      algorithm_parameters: { C: 1, solver: "lbfgs" },
      matrix_format: "dense",
      features: [
        {
          column: "region",
          missing_strategy: "most_frequent",
          fill_value: "unknown",
          encoding: "one_hot",
          ordinal_categories: [],
        },
      ],
      partitions: {
        train: { rows: 140, metrics: { accuracy: 0.95 } },
        test: { rows: 60, metrics: { accuracy: 0.92, f1_macro: 0.9 } },
      },
    },
    {
      id: secondId,
      created_at: "2026-12-26T04:00:00Z",
      completed_at: "2026-12-26T04:00:10Z",
      algorithm_id: "random_forest",
      algorithm_parameters: { max_depth: 8, n_estimators: 200 },
      matrix_format: "sparse",
      features: [
        {
          column: "region",
          missing_strategy: "most_frequent",
          fill_value: "unknown",
          encoding: "ordinal",
          ordinal_categories: ["North", "South", "West"],
        },
      ],
      partitions: {
        train: { rows: 140, metrics: { accuracy: 0.98 } },
        test: { rows: 60, metrics: { accuracy: 0.9 } },
      },
    },
  ],
}

test("selects completed runs and opens the task-specific comparison", async ({
  page,
}) => {
  let comparisonRequest: { job_ids: string[] } | undefined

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

    if (pathname === "/api/training-jobs" && method === "GET") {
      await route.fulfill({
        status: 200,
        json: {
          items: [
            {
              id: firstId,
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
            {
              id: secondId,
              status: "succeeded",
              task_type: "classification",
              algorithm_id: "random_forest",
              matrix_format: "sparse",
              artifact_available: true,
              artifact_size_bytes: 4096,
              created_at: "2026-12-26T04:00:00Z",
              started_at: "2026-12-26T04:00:05Z",
              completed_at: "2026-12-26T04:00:10Z",
            },
          ],
          total: 2,
          limit: 25,
          offset: 0,
        },
      })
      return
    }

    if (pathname === "/api/training-jobs/compare" && method === "POST") {
      expect(request.headers()["x-csrf-token"]).toBe("mock-csrf-token")
      comparisonRequest = request.postDataJSON() as { job_ids: string[] }
      await route.fulfill({ status: 200, json: comparison })
      return
    }

    await route.fulfill({ status: 404, json: { detail: "Not found" } })
  })

  await page.goto("/experiments")
  await expect(
    page.getByRole("heading", { name: "Experiments", level: 2, exact: true })
  ).toBeVisible()

  await page
    .getByRole("checkbox", {
      name: /Select Logistic Regression run created .* for comparison/,
    })
    .check()
  await page
    .getByRole("checkbox", {
      name: /Select Random Forest run created .* for comparison/,
    })
    .check()
  await page.getByRole("button", { name: "Compare selected" }).click()

  await expect(
    page.getByRole("heading", { name: "Experiment comparison" })
  ).toBeVisible()
  await expect(
    page.getByRole("heading", { name: "Test-set metrics" })
  ).toBeVisible()
  await expect(page.getByText("Retail outcomes")).toBeVisible()
  await expect(page.getByText("Macro F1")).toBeVisible()
  await expect(page.getByText("Configuration differences")).toBeVisible()
  expect(comparisonRequest?.job_ids).toEqual([firstId, secondId])
})
