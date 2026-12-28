import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { http, HttpResponse } from "msw"
import { createMemoryRouter, RouterProvider } from "react-router"
import { beforeEach, describe, expect, it } from "vitest"

import { ExperimentWizardPage } from "@/features/experiments/experiment-wizard-page"
import { ExperimentsPage } from "@/features/experiments/experiments-page"
import { TrainingJobPage } from "@/features/training/training-job-page"
import { server } from "@/test/server"

const API = "http://localhost/api"
const datasetId = "5db3a29e-b02d-43eb-a637-2b441b85f971"
const versionId = "9d0af460-ae93-49c2-8de8-94f3f74a3f23"
const trainingJobId = "5ec4d9d3-8abf-4fe8-bc59-4e7ef7ab2930"
const now = "2026-12-22T10:00:00Z"

const dataset = {
  id: datasetId,
  name: "Retail outcomes",
  created_at: now,
  updated_at: now,
  version_count: 2,
  latest_version_number: 2,
}

const readyVersion = {
  id: versionId,
  version_number: 2,
  original_filename: "retail.csv",
  source_format: "csv" as const,
  raw_size_bytes: 1024,
  parquet_size_bytes: 2048,
  status: "ready" as const,
  row_count: 250,
  column_count: 3,
  profile: {
    columns: [
      {
        name: "revenue",
        type: "float",
        null_count: 0,
        distinct_count: 30,
        distinct_count_lower_bound: 30,
        examples: ["125.5", "240.0"],
      },
      {
        name: "region",
        type: "string",
        null_count: 0,
        distinct_count: 4,
        distinct_count_lower_bound: 4,
        examples: ["North", "South"],
      },
      {
        name: "converted",
        type: "boolean",
        null_count: 0,
        distinct_count: 2,
        distinct_count_lower_bound: 2,
        examples: ["true", "false"],
      },
    ],
  },
  error_code: null,
  created_at: now,
  completed_at: now,
}

const processingVersion = {
  ...readyVersion,
  id: "b7b4c8e4-fd72-4b91-ae2b-35ea2d8fdfc1",
  version_number: 1,
  status: "processing" as const,
  profile: null,
  row_count: null,
  column_count: null,
  parquet_size_bytes: null,
  completed_at: null,
}

function renderExperimentRoute(initialPath = "/experiments/new") {
  const router = createMemoryRouter(
    [
      { path: "/experiments", element: <ExperimentsPage /> },
      { path: "/experiments/new", element: <ExperimentWizardPage /> },
      { path: "/training-jobs/:jobId", element: <TrainingJobPage /> },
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

function mockDatasetList(items = [dataset]) {
  return http.get(`${API}/datasets`, () =>
    HttpResponse.json({
      items,
      total: items.length,
      limit: 25,
      offset: 0,
    })
  )
}

function mockDatasetDetail(versions = [readyVersion, processingVersion]) {
  return http.get(`${API}/datasets/${datasetId}`, () =>
    HttpResponse.json({
      id: datasetId,
      name: dataset.name,
      created_at: now,
      updated_at: now,
      versions,
    })
  )
}

beforeEach(() => {
  server.resetHandlers()
})

describe("experiment wizard foundation", () => {
  it("keeps the dataset, version, task, and target when moving between steps", async () => {
    const user = userEvent.setup()
    server.use(mockDatasetList(), mockDatasetDetail())

    renderExperimentRoute()

    const datasetSelect = await screen.findByLabelText("Dataset")
    await user.selectOptions(datasetSelect, datasetId)

    const versionSelect = await screen.findByLabelText("Dataset version")
    await waitFor(() => expect(versionSelect).toBeEnabled())
    const versionOptions = within(versionSelect).getAllByRole("option")
    expect(versionOptions.map((option) => option.textContent)).toEqual([
      "Choose a ready version",
      expect.stringContaining("Version 2"),
    ])
    await user.selectOptions(versionSelect, versionId)
    await user.click(screen.getByRole("button", { name: "Continue" }))

    expect(screen.getByText("Define your prediction task")).toBeInTheDocument()
    await user.click(screen.getByRole("radio", { name: /Classification/ }))
    const targetSelect = screen.getByLabelText("Target column")
    expect(
      within(targetSelect)
        .getAllByRole("option")
        .map((option) => option.getAttribute("value"))
    ).toEqual(["", "revenue", "region", "converted"])
    await user.selectOptions(targetSelect, "region")
    await user.click(screen.getByRole("radio", { name: /Regression/ }))
    expect(targetSelect).toHaveValue("")
    expect(
      within(targetSelect)
        .getAllByRole("option")
        .map((option) => option.getAttribute("value"))
    ).toEqual(["", "revenue"])
    await user.selectOptions(targetSelect, "revenue")
    await user.click(screen.getByRole("button", { name: "Review setup" }))
    expect(
      screen.getByText("Select features and configure cleaning")
    ).toBeInTheDocument()
    expect(
      screen.getByRole("checkbox", { name: "Use region as a feature" })
    ).toBeChecked()
    expect(
      screen.queryByRole("checkbox", { name: "Use revenue as a feature" })
    ).not.toBeInTheDocument()
    await user.click(
      screen.getByRole("checkbox", { name: /^Remove duplicate rows/ })
    )
    await user.click(screen.getByRole("button", { name: "Review setup" }))

    expect(screen.getByText("Configure data splits")).toBeInTheDocument()
    expect(screen.getByLabelText("Training percentage")).toHaveValue(70)
    expect(screen.getByLabelText("Test percentage")).toHaveValue(30)
    await user.click(
      screen.getByRole("checkbox", { name: /Use a separate validation split/ })
    )
    expect(
      screen.getByLabelText("Validation (optional) percentage")
    ).toHaveValue(10)
    const randomSeed = screen.getByLabelText("Random seed")
    await user.clear(randomSeed)
    await user.type(randomSeed, "123")
    await user.click(screen.getByRole("button", { name: "Review setup" }))
    expect(screen.getByText("Review your experiment setup")).toBeInTheDocument()
    expect(screen.getByText("Retail outcomes")).toBeInTheDocument()
    expect(screen.getByText("Regression", { exact: true })).toBeInTheDocument()
    expect(screen.getByText("revenue", { exact: true })).toBeInTheDocument()
    expect(screen.getByText("Remove before splitting")).toBeInTheDocument()
    expect(
      screen.getByText(/60% train · 10% validation · 30% test/)
    ).toBeInTheDocument()
    expect(screen.getByText("123", { exact: true })).toBeInTheDocument()

    await user.click(
      screen.getByRole("button", { name: "Edit splits & checks" })
    )
    expect(screen.getByText("Configure data splits")).toBeInTheDocument()
    expect(
      screen.getByLabelText("Validation (optional) percentage")
    ).toHaveValue(10)
    expect(screen.getByLabelText("Random seed")).toHaveValue(123)
    await user.click(screen.getByRole("button", { name: "Back to features" }))
    expect(
      screen.getByRole("checkbox", { name: /^Remove duplicate rows/ })
    ).toBeChecked()
    await user.click(screen.getByRole("button", { name: "Back" }))
    expect(screen.getByRole("radio", { name: /Regression/ })).toBeChecked()
    expect(screen.getByLabelText("Target column")).toHaveValue("revenue")

    await user.click(screen.getByRole("button", { name: "Back" }))
    expect(screen.getByLabelText("Dataset")).toHaveValue(datasetId)
    expect(screen.getByLabelText("Dataset version")).toHaveValue(versionId)
    await user.click(screen.getByRole("button", { name: "Continue" }))
    expect(screen.getByRole("radio", { name: /Regression/ })).toBeChecked()
    expect(screen.getByLabelText("Target column")).toHaveValue("revenue")
  }, 10_000)

  it("requires at least one feature and a complete ordinal category order", async () => {
    const user = userEvent.setup()
    server.use(mockDatasetList(), mockDatasetDetail())
    renderExperimentRoute()
    await user.selectOptions(await screen.findByLabelText("Dataset"), datasetId)
    await user.selectOptions(
      await screen.findByLabelText("Dataset version"),
      versionId
    )
    await user.click(screen.getByRole("button", { name: "Continue" }))
    await user.click(screen.getByRole("radio", { name: /Classification/ }))
    await user.selectOptions(screen.getByLabelText("Target column"), "revenue")
    await user.click(screen.getByRole("button", { name: "Review setup" }))

    await user.click(
      screen.getByRole("checkbox", { name: "Use region as a feature" })
    )
    await user.click(
      screen.getByRole("checkbox", { name: "Use converted as a feature" })
    )
    expect(screen.getByRole("button", { name: "Review setup" })).toBeDisabled()
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Select at least one feature column"
    )

    await user.click(
      screen.getByRole("checkbox", { name: "Use region as a feature" })
    )
    await user.selectOptions(
      screen.getByLabelText("Encoding for region"),
      "ordinal"
    )
    expect(screen.getByRole("button", { name: "Review setup" })).toBeDisabled()
    const ordinalOrder = screen.getByLabelText(
      "Ordinal category order for region"
    )
    await user.clear(ordinalOrder)
    await user.paste("North\nSouth\nWest\nEast")
    expect(ordinalOrder).toHaveValue("North\nSouth\nWest\nEast")
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Review setup" })).toBeEnabled()
    )
    await user.click(screen.getByRole("button", { name: "Review setup" }))
    expect(screen.getByText("Configure data splits")).toBeInTheDocument()
  })

  it("explains when a singleton target class makes stratification unavailable", async () => {
    const user = userEvent.setup()
    const versionWithRareClass = {
      ...readyVersion,
      profile: {
        columns: readyVersion.profile.columns.map((column) =>
          column.name === "converted"
            ? {
                ...column,
                top_values: [
                  { value: "true", count: 249 },
                  { value: "false", count: 1 },
                ],
              }
            : column
        ),
      },
    }
    server.use(mockDatasetList(), mockDatasetDetail([versionWithRareClass]))
    renderExperimentRoute()

    await user.selectOptions(await screen.findByLabelText("Dataset"), datasetId)
    await user.selectOptions(
      await screen.findByLabelText("Dataset version"),
      versionId
    )
    await user.click(screen.getByRole("button", { name: "Continue" }))
    await user.click(screen.getByRole("radio", { name: /Classification/ }))
    await user.selectOptions(
      screen.getByLabelText("Target column"),
      "converted"
    )
    await user.click(screen.getByRole("button", { name: "Review setup" }))
    await user.click(screen.getByRole("button", { name: "Review setup" }))

    expect(
      screen.getAllByText(/Class “false” has fewer than two rows/)
    ).toHaveLength(2)
    const stratify = screen.getByRole("checkbox", {
      name: /Stratify by target class/,
    })
    expect(stratify).toBeChecked()
    expect(stratify).toBeEnabled()
    await user.click(stratify)
    expect(screen.getByRole("button", { name: "Review setup" })).toBeEnabled()
  })

  it("does not allow queued or processing versions to be selected", async () => {
    const user = userEvent.setup()
    server.use(mockDatasetList(), mockDatasetDetail([processingVersion]))

    renderExperimentRoute()
    await user.selectOptions(await screen.findByLabelText("Dataset"), datasetId)

    expect(
      await screen.findByText(/no ready versions yet/i)
    ).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Continue" })).toBeDisabled()
  })

  it("shows an upload path when the authenticated user has no datasets", async () => {
    server.use(mockDatasetList([]))

    renderExperimentRoute()

    expect(await screen.findByText("No datasets available")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Open datasets" })).toHaveAttribute(
      "href",
      "/datasets"
    )
  })

  it("opens the wizard from the Experiments landing page", async () => {
    const user = userEvent.setup()
    server.use(
      mockDatasetList(),
      http.get(API + "/training-jobs", () =>
        HttpResponse.json({ items: [], total: 0, limit: 25, offset: 0 })
      )
    )

    renderExperimentRoute("/experiments")
    await user.click(
      screen.getByRole("link", { name: "Create New Experiment" })
    )

    expect(
      await screen.findByRole("heading", { name: "Create New Project" })
    ).toBeInTheDocument()
  })

  it("does not proceed when the selected dataset cannot be accessed", async () => {
    const user = userEvent.setup()
    server.use(
      mockDatasetList(),
      http.get(`${API}/datasets/${datasetId}`, () =>
        HttpResponse.json(
          { error: { code: "not_found", message: "Dataset not found." } },
          { status: 404 }
        )
      )
    )

    renderExperimentRoute()
    await user.selectOptions(await screen.findByLabelText("Dataset"), datasetId)

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Dataset not found."
    )
    expect(screen.getByRole("button", { name: "Continue" })).toBeDisabled()
  })

  it("builds a training-only preprocessing preview from the experiment draft", async () => {
    const user = userEvent.setup()
    let requestPayload: Record<string, unknown> | undefined
    server.use(
      mockDatasetList(),
      mockDatasetDetail(),
      http.post(
        `${API}/datasets/${datasetId}/versions/${versionId}/experiment-preview`,
        async ({ request }) => {
          requestPayload = (await request.json()) as Record<string, unknown>
          return HttpResponse.json({
            dataset_rows: 250,
            duplicate_rows_removed: 0,
            target_rows_removed: 0,
            drop_rows_removed: 0,
            usable_rows: 250,
            split_rows: { train: 175, validation: 0, test: 75 },
            matrix_format: "dense",
            matrix_shape: {
              train: [175, 5],
              validation: null,
              test: [75, 5],
            },
            generated_feature_count: 5,
            training_category_counts: { region: 4 },
            unseen_categories: [],
            memory_estimate: {
              dense_bytes: 21000,
              sparse_bytes: 12600,
              selected_bytes: 21000,
              budget_bytes: 2684354560,
              safety_factor: 3,
            },
            feature_names: [
              "revenue__revenue",
              "region__region_north",
              "region__region_south",
              "region__region_east",
              "region__region_west",
            ],
            training_preview: [[125.5, 1, 0, 0, 0]],
            leakage_warnings: [],
            split: {
              train_percent: 70,
              validation_percent: 0,
              test_percent: 30,
              random_seed: 42,
              stratified: true,
            },
            training_only_fit: true,
            estimator_fitted: false,
          })
        }
      )
    )

    renderExperimentRoute()
    await user.selectOptions(await screen.findByLabelText("Dataset"), datasetId)
    await user.selectOptions(
      await screen.findByLabelText("Dataset version"),
      versionId
    )
    await user.click(screen.getByRole("button", { name: "Continue" }))
    await user.click(screen.getByRole("radio", { name: /Classification/ }))
    await user.selectOptions(
      screen.getByLabelText("Target column"),
      "converted"
    )
    await user.click(screen.getByRole("button", { name: "Review setup" }))
    await user.click(screen.getByRole("button", { name: "Review setup" }))
    await user.click(screen.getByRole("button", { name: "Review setup" }))
    await user.click(
      screen.getByRole("button", { name: "Build preprocessing preview" })
    )
    expect(screen.getByLabelText("Matrix format")).toBeInTheDocument()
    await user.click(
      screen.getByRole("button", { name: "Build preprocessing preview" })
    )

    await waitFor(() => expect(requestPayload).toBeDefined())

    expect(
      await screen.findByText("Prepared training preview")
    ).toBeInTheDocument()
    expect(screen.getAllByText("20.51 KiB")).toHaveLength(2)
    expect(
      screen.getByText(/No estimator was fitted, no experiment was saved/)
    ).toBeInTheDocument()
    await waitFor(() => expect(requestPayload).toBeDefined())
    expect(requestPayload).toMatchObject({
      task_type: "classification",
      target_column: "converted",
      remove_duplicates: false,
      train_percent: 70,
      validation_percent: 0,
      test_percent: 30,
      random_seed: 42,
      stratify: true,
      matrix_format: "auto",
      features: [
        {
          column: "revenue",
          missing_strategy: "mean",
          encoding: "one_hot",
        },
        {
          column: "region",
          missing_strategy: "most_frequent",
          encoding: "one_hot",
        },
      ],
    })
  })

  it("submits a catalog-validated training job and opens its live result page", async () => {
    const user = userEvent.setup()
    let submissionPayload: Record<string, unknown> | undefined
    const previewResponse = {
      dataset_rows: 250,
      duplicate_rows_removed: 0,
      target_rows_removed: 0,
      drop_rows_removed: 0,
      usable_rows: 250,
      split_rows: { train: 175, validation: 0, test: 75 },
      matrix_format: "dense",
      matrix_shape: { train: [175, 5], validation: null, test: [75, 5] },
      generated_feature_count: 5,
      training_category_counts: { region: 4 },
      unseen_categories: [],
      memory_estimate: {
        dense_bytes: 21000,
        sparse_bytes: 12600,
        selected_bytes: 21000,
        budget_bytes: 2684354560,
        safety_factor: 3,
      },
      feature_names: ["revenue", "region_north"],
      training_preview: [[125.5, 1]],
      leakage_warnings: [],
      split: {
        train_percent: 70,
        validation_percent: 0,
        test_percent: 30,
        random_seed: 42,
        stratified: true,
      },
      training_only_fit: true,
      estimator_fitted: false,
    }
    const jobDetail = {
      id: trainingJobId,
      status: "succeeded",
      stage: "completed",
      algorithm_id: "logistic_regression",
      task_type: "classification",
      matrix_format: "dense",
      attempt_count: 1,
      memory_estimate_bytes: 21000,
      memory_budget_bytes: 2684354560,
      train_rows: 175,
      generated_feature_count: 5,
      cancel_requested: false,
      error_code: null,
      result: {
        algorithm_id: "logistic_regression",
        task_type: "classification",
        matrix_format: "dense",
        split_rows: { train: 175, validation: 0, test: 75 },
        partitions: {
          train: { rows: 175, metrics: { accuracy: 0.94 } },
          test: {
            rows: 75,
            metrics: { accuracy: 0.88, f1_macro: 0.87 },
            class_labels: ["no", "yes"],
            confusion_matrix: [
              [34, 4],
              [5, 32],
            ],
            curves: {
              roc: [
                { false_positive_rate: 0, true_positive_rate: 0 },
                { false_positive_rate: 1, true_positive_rate: 1 },
              ],
            },
          },
        },
      },
      experiment_setup: {
        dataset_id: datasetId,
        dataset_name: "Retail outcomes",
        dataset_version_id: versionId,
        task_type: "classification",
        target_column: "converted",
        features: [
          {
            column: "revenue",
            missing_strategy: "mean",
            fill_value: "0",
            encoding: "one_hot",
            ordinal_categories: [],
          },
          {
            column: "region",
            missing_strategy: "most_frequent",
            fill_value: "0",
            encoding: "one_hot",
            ordinal_categories: [],
          },
        ],
        remove_duplicates: false,
        train_percent: 70,
        validation_percent: 0,
        test_percent: 30,
        random_seed: 42,
        stratify: true,
        matrix_format: "auto",
        algorithm_id: "logistic_regression",
        algorithm_parameters: { C: 1, solver: "lbfgs", max_depth: null },
      },
      artifact_available: true,
      artifact_size_bytes: 2048,
      elapsed_seconds: 1.25,
      created_at: now,
      started_at: now,
      heartbeat_at: now,
      completed_at: now,
    }
    server.use(
      mockDatasetList(),
      mockDatasetDetail(),
      http.get(API + "/training-jobs", () =>
        HttpResponse.json({
          items: [
            {
              id: trainingJobId,
              status: "succeeded",
              task_type: "classification",
              algorithm_id: "logistic_regression",
              matrix_format: "dense",
              artifact_available: true,
              artifact_size_bytes: 2048,
              created_at: now,
              started_at: now,
              completed_at: now,
            },
          ],
          total: 1,
          limit: 25,
          offset: 0,
        })
      ),
      http.get(API + "/training-jobs/algorithms", () =>
        HttpResponse.json({
          items: [
            {
              id: "logistic_regression",
              display_name: "Logistic Regression",
              task_type: "classification",
              available: true,
              unavailable_reason: null,
              parameters: [
                {
                  name: "C",
                  kind: "number",
                  default: 1,
                  description: "Inverse regularization strength.",
                  choices: [],
                  minimum: 0.00000001,
                  maximum: 1000000,
                  nullable: false,
                },
                {
                  name: "solver",
                  kind: "choice",
                  default: "lbfgs",
                  description: "Optimization algorithm.",
                  choices: ["lbfgs", "liblinear"],
                  minimum: null,
                  maximum: null,
                  nullable: false,
                },
                {
                  name: "max_depth",
                  kind: "integer",
                  default: null,
                  description:
                    "Maximum tree depth; null allows unlimited depth.",
                  choices: [],
                  minimum: 1,
                  maximum: 1000,
                  nullable: true,
                },
              ],
              sparse_supported: true,
              sparse_restrictions: [],
            },
          ],
        })
      ),
      http.post(
        API +
          "/datasets/" +
          datasetId +
          "/versions/" +
          versionId +
          "/experiment-preview",
        () => HttpResponse.json(previewResponse)
      ),
      http.post(
        API +
          "/datasets/" +
          datasetId +
          "/versions/" +
          versionId +
          "/training-jobs",
        async ({ request }) => {
          submissionPayload = (await request.json()) as Record<string, unknown>
          return HttpResponse.json(
            {
              id: trainingJobId,
              status: "queued",
              task_type: "classification",
              algorithm_id: "logistic_regression",
              matrix_format: "dense",
              memory_estimate_bytes: 21000,
              memory_budget_bytes: 2684354560,
              train_rows: 175,
              generated_feature_count: 5,
              created_at: now,
            },
            { status: 202 }
          )
        }
      ),
      http.get(API + "/training-jobs/" + trainingJobId, () =>
        HttpResponse.json(jobDetail)
      ),
      http.get(API + "/training-jobs/" + trainingJobId + "/logs", () =>
        HttpResponse.json({ items: [], next_cursor: 0 })
      )
    )

    renderExperimentRoute()
    await user.selectOptions(await screen.findByLabelText("Dataset"), datasetId)
    await user.selectOptions(
      await screen.findByLabelText("Dataset version"),
      versionId
    )
    await user.click(screen.getByRole("button", { name: "Continue" }))
    await user.click(screen.getByRole("radio", { name: /Classification/ }))
    await user.selectOptions(
      screen.getByLabelText("Target column"),
      "converted"
    )
    await user.click(screen.getByRole("button", { name: "Review setup" }))
    await user.click(screen.getByRole("button", { name: "Review setup" }))
    await user.click(screen.getByRole("button", { name: "Review setup" }))
    await user.click(
      screen.getByRole("button", { name: "Build preprocessing preview" })
    )
    await user.click(
      screen.getByRole("button", { name: "Build preprocessing preview" })
    )
    expect(
      await screen.findByText("Prepared training preview")
    ).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Choose algorithm" }))
    expect(await screen.findByLabelText("Estimator")).toHaveValue(
      "logistic_regression"
    )
    expect(screen.getByLabelText("C")).toHaveValue(1)
    expect(screen.getByLabelText("max_depth")).toHaveValue(null)
    await user.click(screen.getByRole("button", { name: "Start training" }))

    expect(
      await screen.findByRole("heading", { name: "Training run" })
    ).toBeInTheDocument()
    expect(await screen.findByText("Evaluation metrics")).toBeInTheDocument()
    expect(
      await screen.findByText("ROC curve", {}, { timeout: 10_000 })
    ).toBeInTheDocument()
    expect(screen.getByText("Verified artifact saved")).toBeInTheDocument()
    await waitFor(() => expect(submissionPayload).toBeDefined())
    expect(submissionPayload).toMatchObject({
      task_type: "classification",
      target_column: "converted",
      algorithm_id: "logistic_regression",
      algorithm_parameters: { C: 1, solver: "lbfgs", max_depth: null },
      matrix_format: "auto",
    })

    await user.click(
      screen.getByRole("link", { name: "Review experiment setup" })
    )
    expect(await screen.findByLabelText("Estimator")).toHaveValue(
      "logistic_regression"
    )
    expect(screen.getByLabelText("C")).toHaveValue(1)
    expect(screen.getByLabelText("max_depth")).toHaveValue(null)

    const setupSteps = screen.getByRole("navigation", {
      name: "Experiment setup steps",
    })
    await user.click(
      within(setupSteps).getByRole("button", { name: /Features & cleaning/ })
    )
    expect(
      screen.getByRole("checkbox", { name: "Use region as a feature" })
    ).toBeChecked()
    await user.click(
      within(setupSteps).getByRole("button", { name: /Splits & checks/ })
    )
    expect(screen.getByLabelText("Training percentage")).toHaveValue(70)
    expect(screen.getByLabelText("Random seed")).toHaveValue(42)
    await user.click(
      within(setupSteps).getByRole("button", { name: /Dataset/ })
    )
    expect(screen.getByLabelText("Dataset")).toHaveValue(datasetId)
    expect(screen.getByLabelText("Dataset version")).toHaveValue(versionId)

    await user.click(screen.getByRole("link", { name: /Back to Experiments/ }))
    await user.click(
      await screen.findByRole("link", { name: /Logistic Regression/ })
    )
    expect(
      await screen.findByRole("link", { name: "Review experiment setup" })
    ).toBeInTheDocument()
    await user.click(
      screen.getByRole("link", { name: "Review experiment setup" })
    )

    const restoredSteps = screen.getByRole("navigation", {
      name: "Experiment setup steps",
    })
    await user.click(
      within(restoredSteps).getByRole("button", { name: /Features & cleaning/ })
    )
    expect(
      await screen.findByRole("checkbox", { name: "Use region as a feature" })
    ).toBeChecked()
    await user.click(
      within(restoredSteps).getByRole("button", { name: /Splits & checks/ })
    )
    expect(screen.getByLabelText("Training percentage")).toHaveValue(70)
    expect(screen.getByLabelText("Random seed")).toHaveValue(42)
    await user.click(
      within(restoredSteps).getByRole("button", { name: /Preview/ })
    )
    expect(
      await screen.findByText("Prepared training preview")
    ).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Choose algorithm" }))
    expect(await screen.findByLabelText("Estimator")).toHaveValue(
      "logistic_regression"
    )
    expect(screen.getByLabelText("C")).toHaveValue(1)
    expect(screen.getByLabelText("max_depth")).toHaveValue(null)
  }, 15_000)
})
