import { randomUUID } from "node:crypto"
import { expect, test } from "@playwright/test"

test("@live authenticated dataset, training and artifact lifecycle uses real services", async ({
  page,
}) => {
  test.skip(
    process.env.MCCARTHY_LIVE_E2E !== "1",
    "Run through scripts/stack-smoke.ps1 against disposable PostgreSQL and Redis."
  )
  // This scenario covers account setup, ingestion, training, artifact deletion
  // and account security against real services rather than a mocked API.
  test.setTimeout(360_000)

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
  const cohortRows = ["customer_id,region,amount,churn"]
  for (let index = 0; index < 60; index += 1) {
    const customerId = String(index + 1).padStart(6, "0")
    const region = ["north", "south", "east", "west"][index % 4]
    const amount = 10 + index
    const churn = index % 2 === 0 ? "no" : "yes"
    cohortRows.push(`${customerId},${region},${amount},${churn}`)
  }

  await page.getByLabel("Choose a dataset file").setInputFiles({
    name: "cohort-live.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(`${cohortRows.join("\n")}\n`),
  })
  await page.getByRole("button", { name: "Upload dataset" }).click()
  await expect(page).toHaveURL(/\/datasets\/[0-9a-f-]{36}$/)
  await expect(page.getByRole("heading", { name: datasetName })).toBeVisible()
  await expect(
    page.getByRole("button", { name: /Version 1 Ready/ })
  ).toBeVisible({ timeout: 120_000 })
  await expect(page.getByText("Data preview", { exact: true })).toBeVisible()
  await expect(
    page.getByRole("cell", { name: "000001", exact: true })
  ).toBeVisible()
  await expect(
    page.getByRole("cell", { name: "10", exact: true })
  ).toBeVisible()
  await expect(
    page.getByRole("heading", { name: "Explore your data" })
  ).toBeVisible()

  // Exercise the complete wizard and its preprocessing endpoint against the
  // same PostgreSQL, Redis, Parquet storage, API, and worker-backed dataset.
  await page.getByRole("link", { name: "Experiments" }).click()
  await page.getByRole("link", { name: "Set up your first experiment" }).click()
  await page.locator("#experiment-dataset").selectOption({
    label: "Live cohort data · 1 version",
  })
  const datasetId = await page.locator("#experiment-dataset").inputValue()
  await page.locator("#experiment-version").selectOption({
    label: "Version 1 · cohort-live.csv · 60 rows",
  })
  const versionId = await page.locator("#experiment-version").inputValue()
  await page.getByRole("button", { name: "Continue" }).click()

  await page.getByRole("radio", { name: /Classification/ }).check()
  await page.locator("#experiment-target").selectOption("churn")
  await page.getByRole("button", { name: "Review setup" }).click()
  await expect(
    page.getByText("Select features and configure cleaning", { exact: true })
  ).toBeVisible()
  await expect(page.getByLabel("Use amount as a feature")).toBeChecked()
  await expect(page.getByLabel("Use region as a feature")).toBeChecked()
  await page.getByRole("button", { name: "Review setup" }).click()
  await expect(
    page.getByText("Configure data splits", { exact: true })
  ).toBeVisible()
  await page.getByRole("button", { name: "Review setup" }).click()
  await expect(
    page.getByText("Review your experiment setup", { exact: true })
  ).toBeVisible()

  await page
    .getByRole("button", { name: "Build preprocessing preview" })
    .click()
  await expect(
    page.getByText("Preprocessing preview", { exact: true })
  ).toBeVisible()
  const previewResponsePromise = page.waitForResponse(
    (response) =>
      response.url().includes("/experiment-preview") &&
      response.request().method() === "POST"
  )
  await page
    .getByRole("button", { name: "Build preprocessing preview" })
    .click()
  const previewResponse = await previewResponsePromise
  expect(previewResponse.status()).toBe(200)
  const previewBody = await previewResponse.json()
  expect(previewBody.dataset_rows).toBe(60)
  expect(previewBody.usable_rows).toBe(60)
  expect(previewBody.training_only_fit).toBe(true)
  expect(previewBody.estimator_fitted).toBe(false)
  expect(previewResponse.headers()["cache-control"]).toBe("no-store")
  await expect(
    page.getByText("Prepared training preview", { exact: true })
  ).toBeVisible()
  await expect(
    page.getByText("No estimator was fitted", { exact: false })
  ).toBeVisible()

  // Submit a catalog-owned estimator to the durable training queue, then follow
  // the real worker through evaluation and private artifact publication.
  await page.getByRole("button", { name: "Choose algorithm" }).click()
  await page.getByLabel("Estimator").selectOption("decision_tree_classifier")
  await expect(page.getByRole("spinbutton", { name: "max_depth" })).toHaveValue(
    ""
  )
  await page.getByRole("button", { name: "Start training" }).click()
  await expect(page).toHaveURL(/\/training-jobs\/[0-9a-f-]{36}$/)
  const firstRunId = new URL(page.url()).pathname.split("/").at(-1)
  expect(firstRunId).toBeTruthy()
  await expect(
    page.getByRole("heading", { name: "Training run" })
  ).toBeVisible()
  await expect(
    page.getByText(
      "Training, evaluation and artifact verification completed successfully."
    )
  ).toBeVisible({ timeout: 120_000 })
  await expect(
    page.getByText("Evaluation metrics", { exact: true })
  ).toBeVisible()
  await expect(page.getByRole("img", { name: "ROC curve" })).toBeVisible({
    timeout: 30_000,
  })
  await expect(
    page.getByText("Verified artifact saved", { exact: true })
  ).toBeVisible()

  await page.getByRole("link", { name: "Review experiment setup" }).click()
  await expect(page).toHaveURL(/\/experiments\/new$/)
  await expect(page.getByLabel("Estimator")).toHaveValue(
    "decision_tree_classifier"
  )
  await expect(page.getByRole("spinbutton", { name: "max_depth" })).toHaveValue(
    ""
  )
  const setupSteps = page.getByRole("navigation", {
    name: "Experiment setup steps",
  })
  await setupSteps.getByRole("button", { name: /Features & cleaning/ }).click()
  await expect(page.getByLabel("Use amount as a feature")).toBeChecked()
  await expect(page.getByLabel("Use region as a feature")).toBeChecked()
  await setupSteps.getByRole("button", { name: /Dataset/ }).click()
  await expect(page.locator("#experiment-dataset")).toHaveValue(datasetId)
  await expect(page.locator("#experiment-version")).toHaveValue(versionId)

  // Reopen the run from the Experiments list. The review action must come from
  // the persisted job configuration, not the original navigation state.
  await page.getByRole("link", { name: "Experiments", exact: true }).click()
  await page.getByRole("link", { name: /Decision Tree Classifier/ }).click()
  await expect(
    page.getByRole("link", { name: "Review experiment setup" })
  ).toBeVisible()
  await page.getByRole("link", { name: "Review experiment setup" }).click()
  await expect(page).toHaveURL(/\/experiments\/new$/)
  const persistedSteps = page.getByRole("navigation", {
    name: "Experiment setup steps",
  })
  await persistedSteps
    .getByRole("button", { name: /Features & cleaning/ })
    .click()
  await expect(page.getByLabel("Use amount as a feature")).toBeChecked()
  await expect(page.getByLabel("Use region as a feature")).toBeChecked()
  await persistedSteps.getByRole("button", { name: /Splits & checks/ }).click()
  await expect(page.getByLabel("Training percentage")).toHaveValue("70")
  await expect(page.getByLabel("Random seed")).toHaveValue("42")

  // A second, compatible run is submitted through the browser's authenticated API
  // context and processed by the real training worker. This closes the gap where the
  // comparison contract previously used a fabricated successful-run fixture.
  const origin = new URL(page.url()).origin
  const csrfResponse = await page.request.get(`${origin}/api/auth/csrf`)
  expect(csrfResponse.status()).toBe(200)
  const csrfToken = (await csrfResponse.json()).csrf_token as string
  const secondRunResponse = await page.request.post(
    `${origin}/api/datasets/${datasetId}/versions/${versionId}/training-jobs`,
    {
      headers: { "X-CSRF-Token": csrfToken },
      data: {
        task_type: "classification",
        target_column: "churn",
        features: [
          { column: "amount", missing_strategy: "mean" },
          {
            column: "region",
            missing_strategy: "most_frequent",
            encoding: "one_hot",
          },
        ],
        remove_duplicates: false,
        train_percent: 70,
        validation_percent: 0,
        test_percent: 30,
        random_seed: 42,
        stratify: true,
        matrix_format: "auto",
        algorithm_id: "random_forest_classifier",
        algorithm_parameters: { n_estimators: 50, max_depth: 5 },
      },
    }
  )
  expect(secondRunResponse.status()).toBe(202)
  const secondRunId = (await secondRunResponse.json()).id as string
  await page.goto(`/training-jobs/${secondRunId}`)
  await expect(
    page.getByText(
      "Training, evaluation and artifact verification completed successfully."
    )
  ).toBeVisible({ timeout: 120_000 })
  await expect(
    page.getByText("Verified artifact saved", { exact: true })
  ).toBeVisible()

  // Compare the two real worker-backed runs, then register both as immutable
  // versions of one logical model and inspect the downloaded portable bundle.
  await page.getByRole("link", { name: "Experiments", exact: true }).click()
  await page
    .getByRole("checkbox", { name: /Select Decision Tree Classifier run/ })
    .check()
  await page
    .getByRole("checkbox", { name: /Select Random Forest Classifier run/ })
    .check()
  await page.getByRole("button", { name: "Compare selected" }).click()
  await expect(page).toHaveURL(/\/experiments\/compare\?runs=/)
  const testMetricsTable = page.getByRole("table").first()
  await expect(
    testMetricsTable.getByRole("columnheader", {
      name: /Run 1 · Decision Tree Classifier/,
    })
  ).toBeVisible()
  await expect(
    testMetricsTable.getByRole("columnheader", {
      name: /Run 2 · Random Forest Classifier/,
    })
  ).toBeVisible()

  await page.goto("/experiments")
  await page.locator(`a[href*="registerRun"][href*="${firstRunId}"]`).click()
  const registrationDialog = page.getByRole("dialog", {
    name: "Register a model",
  })
  await registrationDialog.getByLabel("Model name").fill("Live Churn Model")
  await registrationDialog
    .getByLabel("Description (optional)")
    .fill("Worker-backed model registry lifecycle")
  await registrationDialog
    .getByRole("button", { name: "Register model", exact: true })
    .click()
  await expect(page).toHaveURL(/\/models\/[0-9a-f-]{36}$/)
  await expect(
    page.getByRole("heading", { name: "Live Churn Model" })
  ).toBeVisible()
  await expect(
    page.getByText("1 saved version", { exact: false })
  ).toBeVisible()

  await page.getByRole("button", { name: "Add version" }).click()
  const appendDialog = page.getByRole("dialog", { name: "Add a model version" })
  await appendDialog.locator("#append-source-run").selectOption(secondRunId)
  await appendDialog
    .getByRole("button", { name: "Add version", exact: true })
    .click()
  await expect(
    page.getByText("2 saved versions", { exact: false })
  ).toBeVisible()

  const bundleResponsePromise = page.waitForResponse(
    (response) =>
      response.url().includes("/bundle") &&
      response.request().method() === "GET"
  )
  const downloadPromise = page.waitForEvent("download")
  await page.getByRole("button", { name: "Download bundle" }).first().click()
  const bundleResponse = await bundleResponsePromise
  expect(bundleResponse.status()).toBe(200)
  expect(bundleResponse.headers()["content-type"]).toContain("application/zip")
  const bundleBytes = await bundleResponse.body()
  expect(bundleBytes.subarray(0, 2).toString()).toBe("PK")
  const bundleDownload = await downloadPromise
  expect(bundleDownload.suggestedFilename()).toMatch(/\.zip$/)

  await page.getByRole("link", { name: "Datasets" }).click()
  await expect(
    page.getByRole("heading", { name: "Datasets", level: 2 })
  ).toBeVisible()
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
      "I understand this permanently deletes this dataset, its experiments, registered versions and listed stored files."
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
