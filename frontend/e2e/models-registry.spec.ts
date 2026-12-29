import { expect, test } from "@playwright/test"

const modelId = "11111111-1111-4111-8111-111111111111"
const firstRunId = "22222222-2222-4222-8222-222222222222"
const secondRunId = "33333333-3333-4333-8333-333333333333"
const firstVersionId = "44444444-4444-4444-8444-444444444444"
const secondVersionId = "55555555-5555-4555-8555-555555555555"

const model = {
  id: modelId,
  name: "Customer Conversion Model",
  description: "Predicts customer conversion.",
  created_at: "2026-12-28T10:00:00Z",
  updated_at: "2026-12-29T10:00:00Z",
  version_count: 1,
  latest_version_number: 1,
}

function makeVersion(
  versionId: string,
  versionNumber: number,
  sourceRunId: string
) {
  return {
    id: versionId,
    model_id: modelId,
    version_number: versionNumber,
    source_training_job_id: sourceRunId,
    dataset_id: "66666666-6666-4666-8666-666666666666",
    dataset_version_id: "77777777-7777-4777-8777-777777777777",
    dataset_name: "Retail outcomes",
    dataset_version_number: 2,
    task_type: "classification",
    algorithm_id: "logistic_regression",
    matrix_format: "dense",
    algorithm_parameters: { C: 1 },
    experiment_config: { target_column: "converted" },
    evaluation_snapshot: {
      partitions: {
        test: { rows: 30, metrics: { accuracy: 0.92, f1_macro: 0.9 } },
      },
    },
    artifact_size_bytes: 4096,
    artifact_sha256: "a".repeat(64),
    manifest_size_bytes: 512,
    manifest_metadata: {
      schema_version: 1,
      format: "skops",
      library_versions: { numpy: "2.5.5", "scikit-learn": "1.9.1" },
    },
    created_at: "2026-12-29T10:00:00Z",
  }
}

const firstVersion = makeVersion(firstVersionId, 1, firstRunId)
const secondVersion = makeVersion(secondVersionId, 2, secondRunId)

const trainingJobs = [
  {
    id: firstRunId,
    status: "succeeded",
    task_type: "classification",
    algorithm_id: "logistic_regression",
    matrix_format: "dense",
    artifact_available: true,
    artifact_size_bytes: 4096,
    created_at: "2026-12-28T09:00:00Z",
    started_at: "2026-12-28T09:00:05Z",
    completed_at: "2026-12-28T09:00:10Z",
  },
  {
    id: secondRunId,
    status: "succeeded",
    task_type: "classification",
    algorithm_id: "random_forest_classifier",
    matrix_format: "dense",
    artifact_available: true,
    artifact_size_bytes: 8192,
    created_at: "2026-12-29T09:00:00Z",
    started_at: "2026-12-29T09:00:05Z",
    completed_at: "2026-12-29T09:00:10Z",
  },
]

test("registers a model, appends a version and downloads a model bundle", async ({
  page,
}) => {
  let registeredPayload: Record<string, unknown> | undefined
  let appendedPayload: Record<string, unknown> | undefined
  let versions = [firstVersion]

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

    if (pathname === "/api/models" && method === "GET") {
      await route.fulfill({
        status: 200,
        json: {
          items: registeredPayload ? [model] : [],
          total: registeredPayload ? 1 : 0,
          limit: 50,
          offset: 0,
        },
      })
      return
    }

    if (pathname === "/api/models" && method === "POST") {
      expect(request.headers()["x-csrf-token"]).toBe("mock-csrf-token")
      registeredPayload = request.postDataJSON() as Record<string, unknown>
      await route.fulfill({
        status: 201,
        json: { model, version: firstVersion },
      })
      return
    }

    if (pathname === `/api/models/${modelId}` && method === "GET") {
      await route.fulfill({ status: 200, json: model })
      return
    }

    if (pathname === `/api/models/${modelId}/versions` && method === "GET") {
      await route.fulfill({
        status: 200,
        json: {
          items: versions,
          total: versions.length,
          limit: 100,
          offset: 0,
        },
      })
      return
    }

    if (pathname === "/api/training-jobs" && method === "GET") {
      await route.fulfill({
        status: 200,
        json: {
          items: trainingJobs,
          total: trainingJobs.length,
          limit: 100,
          offset: 0,
        },
      })
      return
    }

    if (pathname === `/api/models/${modelId}/versions` && method === "POST") {
      expect(request.headers()["x-csrf-token"]).toBe("mock-csrf-token")
      appendedPayload = request.postDataJSON() as Record<string, unknown>
      versions = [secondVersion, firstVersion]
      await route.fulfill({
        status: 201,
        json: {
          model: { ...model, version_count: 2, latest_version_number: 2 },
          version: secondVersion,
        },
      })
      return
    }

    if (/^\/api\/models\/[^/]+\/versions\/[^/]+\/bundle$/.test(pathname)) {
      await route.fulfill({
        status: 200,
        contentType: "application/zip",
        headers: {
          "content-disposition":
            'attachment; filename="customer-conversion-model-v1.zip"',
          "cache-control": "private, no-store",
        },
        body: Buffer.from([0x50, 0x4b, 0x03, 0x04]),
      })
      return
    }

    await route.fulfill({ status: 404, json: { detail: "Not found" } })
  })

  await page.goto("/models")
  await expect(page.getByText("No registered models yet")).toBeVisible()
  await page.getByRole("button", { name: "Register a model" }).click()
  await page.getByLabel("Model name").fill("Customer Conversion Model")
  await page
    .getByLabel("Description (optional)")
    .fill("Predicts customer conversion.")
  await page.getByRole("button", { name: "Register model" }).click()

  await expect(
    page.getByRole("heading", { name: "Version history" })
  ).toBeVisible()
  await expect(page.getByText("Version 1")).toBeVisible()
  expect(registeredPayload).toMatchObject({
    name: "Customer Conversion Model",
    description: "Predicts customer conversion.",
    source_training_job_id: firstRunId,
  })

  await page.getByRole("button", { name: "Add version" }).click()
  const appendDialog = page.getByRole("dialog", { name: "Add a model version" })
  await expect(appendDialog).toBeVisible()
  await expect(appendDialog.getByRole("option")).toHaveCount(2)
  await appendDialog.getByRole("button", { name: "Add version" }).click()
  await expect(page.getByText("Version 2")).toBeVisible()
  expect(appendedPayload).toEqual({ source_training_job_id: secondRunId })

  const downloadPromise = page.waitForEvent("download")
  await page.getByRole("button", { name: "Download bundle" }).first().click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe("customer-conversion-model-v1.zip")
})
