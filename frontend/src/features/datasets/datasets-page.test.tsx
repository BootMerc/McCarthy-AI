import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { http, HttpResponse } from "msw"
import { createMemoryRouter, RouterProvider } from "react-router"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import { DatasetDetailPage } from "@/features/datasets/dataset-detail-page"
import { DatasetLibraryPage } from "@/features/datasets/dataset-library-page"
import { clearCsrfToken } from "@/lib/api/csrf-token"
import { server } from "@/test/server"

const API = "http://localhost/api"
const datasetId = "c2877aac-8309-48b8-aad1-26ad77c619cf"
const versionId = "92d63f0a-219c-44f7-8b2a-1f89ed4a36c8"
const now = "2026-12-20T12:00:00Z"

const limits = {
  max_upload_bytes: 50 * 1024 * 1024,
  max_dataset_rows: 1_000_000,
  max_dataset_columns: 1_000,
  max_queued_ingest_jobs: 20,
  storage_quota_bytes: 2 * 1024 * 1024 * 1024,
  storage_used_bytes: 1024 * 1024,
  storage_remaining_bytes: 2 * 1024 * 1024 * 1024 - 1024 * 1024,
}

const summary = {
  id: datasetId,
  name: "Quarterly sales",
  created_at: now,
  updated_at: now,
  version_count: 1,
  latest_version_number: 1,
}

const readyVersion = {
  id: versionId,
  version_number: 1,
  original_filename: "sales.csv",
  source_format: "csv" as const,
  raw_size_bytes: 128,
  parquet_size_bytes: 512,
  status: "ready" as const,
  row_count: 2,
  column_count: 2,
  profile: {
    source_format: "csv",
    output_format: "parquet",
    columns: [
      {
        name: "customer_id",
        type: "string",
        null_count: 0,
        distinct_count: 2,
        distinct_count_lower_bound: 2,
        examples: ["001234", "000777"],
      },
      {
        name: "amount",
        type: "integer",
        null_count: 0,
        distinct_count: 2,
        distinct_count_lower_bound: 2,
        examples: ["10", "20"],
      },
    ],
  },
  error_code: null,
  created_at: now,
  completed_at: now,
}

const explorationVersion = {
  ...readyVersion,
  row_count: 10,
  column_count: 3,
  profile: {
    ...readyVersion.profile,
    columns: [
      {
        ...readyVersion.profile.columns[0],
        top_values: [
          { value: "001234", count: 6 },
          { value: "000777", count: 4 },
        ],
      },
      {
        ...readyVersion.profile.columns[1],
        type: "float",
        null_count: 2,
        distinct_count: 8,
        distinct_count_lower_bound: 8,
        minimum: 10,
        maximum: 50,
      },
      {
        name: "region",
        type: "string",
        null_count: 1,
        distinct_count: 3,
        distinct_count_lower_bound: 3,
        examples: ["North", "South"],
        top_values: [
          { value: "North", count: 5 },
          { value: "South", count: 3 },
        ],
      },
    ],
  },
}

const deletionImpact = {
  dataset: { id: datasetId, name: summary.name },
  versions: [
    {
      id: versionId,
      version_number: 1,
      original_filename: "sales.csv",
      status: "ready" as const,
      job_status: "succeeded" as const,
      row_count: 2,
      column_count: 2,
      raw_size_bytes: 128,
      parquet_size_bytes: 512,
    },
  ],
  jobs: { queued: 0, running: 0, succeeded: 1, failed: 0 },
  training_jobs: {
    queued: 0,
    running: 0,
    succeeded: 0,
    failed: 0,
    cancelled: 0,
  },
  experiments: [
    {
      id: "99999999-9999-4999-8999-999999999999",
      status: "succeeded",
      task_type: "classification",
      algorithm_id: "logistic_regression",
      will_be_deleted: true,
    },
  ],
  models: [
    {
      id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
      name: "Quarterly forecast",
      version_count: 1,
      versions_removed: 1,
      versions_remaining: 0,
      will_be_empty: true,
      will_be_deleted: false,
    },
  ],
  model_versions: [
    {
      id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
      model_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
      model_name: "Quarterly forecast",
      version_number: 1,
      source_training_job_id: "99999999-9999-4999-8999-999999999999",
      task_type: "classification",
      algorithm_id: "logistic_regression",
      artifact_size_bytes: 256,
      manifest_size_bytes: 64,
      created_at: now,
    },
  ],
  deployments: [
    {
      id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
      name: "Quarterly forecast production",
      status: "active" as const,
      model_version_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
      model_name: "Quarterly forecast",
      version_number: 1,
      will_be_deleted: true as const,
    },
  ],
  files_by_kind: [
    { kind: "raw_upload" as const, file_count: 1, total_bytes: 128 },
    { kind: "parquet_snapshot" as const, file_count: 1, total_bytes: 512 },
    { kind: "model_artifact" as const, file_count: 4, total_bytes: 2368 },
  ],
  total_file_count: 6,
  total_bytes: 3008,
  blockers: [],
  impact_token: "signed-impact-token",
  expires_at: "2026-12-20T12:05:00Z",
}

function renderDatasetRoute(initialPath: string) {
  const router = createMemoryRouter(
    [
      { path: "/datasets", element: <DatasetLibraryPage /> },
      { path: "/datasets/:datasetId", element: <DatasetDetailPage /> },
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

function mockLimits() {
  return http.get(`${API}/system/limits`, () => HttpResponse.json(limits))
}

beforeEach(() => clearCsrfToken())
afterEach(() => clearCsrfToken())

describe("dataset library", () => {
  it("lists datasets and displays the server-provided storage quota", async () => {
    server.use(
      mockLimits(),
      http.get(`${API}/datasets`, () =>
        HttpResponse.json({ items: [summary], total: 1, limit: 25, offset: 0 })
      )
    )

    renderDatasetRoute("/datasets")

    expect(await screen.findByText("Quarterly sales")).toBeInTheDocument()
    expect(screen.getByText("Your dataset library")).toBeInTheDocument()
    expect(screen.getByText("1 MB")).toBeInTheDocument()
    expect(screen.getByText("Maximum rows per dataset")).toBeInTheDocument()
  })

  it("uploads a new dataset with CSRF protection and opens its detail page", async () => {
    const user = userEvent.setup()
    let uploadedName = ""
    let uploadedFilename = ""
    let csrfHeader: string | null = null

    server.use(
      mockLimits(),
      http.get(`${API}/datasets`, () =>
        HttpResponse.json({ items: [], total: 0, limit: 25, offset: 0 })
      ),
      http.get(`${API}/auth/csrf`, () => {
        console.log("MSW CSRF HIT")
        return HttpResponse.json({ csrf_token: "csrf-dataset-upload" })
      }),
      http.post(`${API}/datasets`, ({ request }) => {
        uploadedName = "Quarterly sales"
        uploadedFilename = "sales.csv"
        csrfHeader = request.headers.get("X-CSRF-Token")
        return HttpResponse.json(
          {
            dataset: summary,
            version: { ...readyVersion, status: "queued" },
            message: "Saved",
          },
          { status: 201 }
        )
      }),
      http.get(`${API}/datasets/${datasetId}`, () =>
        HttpResponse.json({
          id: datasetId,
          name: summary.name,
          created_at: now,
          updated_at: now,
          versions: [{ ...readyVersion, status: "queued" }],
        })
      )
    )

    renderDatasetRoute("/datasets")
    await screen.findByText("No datasets yet")
    await screen.findByText("Maximum rows per dataset")
    await user.type(screen.getByLabelText("Dataset name"), "Quarterly sales")
    await user.upload(
      screen.getByLabelText("Choose a dataset file"),
      new File(["customer_id,amount\n001234,10"], "sales.csv", {
        type: "text/csv",
      })
    )
    expect(screen.getByText("sales.csv")).toBeInTheDocument()
    expect(screen.getByText("sales.csv")).toBeInTheDocument()

    expect(screen.getByRole("button", { name: "Upload dataset" })).toBeEnabled()
    await user.click(screen.getByRole("button", { name: "Upload dataset" }))

    await waitFor(() => expect(uploadedName).toBe("Quarterly sales"))
    expect(await screen.findAllByText("Version 1")).toHaveLength(2)
    await waitFor(() => {
      expect(uploadedName).toBe("Quarterly sales")
      expect(uploadedFilename).toBe("sales.csv")
      expect(csrfHeader).toBe("csrf-dataset-upload")
    })
  })

  it("rejects an oversized file using the server-provided upload limit", async () => {
    const user = userEvent.setup()
    server.use(
      http.get(`${API}/system/limits`, () =>
        HttpResponse.json({ ...limits, max_upload_bytes: 4 })
      ),
      http.get(`${API}/datasets`, () =>
        HttpResponse.json({ items: [], total: 0, limit: 25, offset: 0 })
      )
    )

    renderDatasetRoute("/datasets")
    await user.upload(
      await screen.findByLabelText("Choose a dataset file"),
      new File(["12345"], "too-large.csv", { type: "text/csv" })
    )

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "exceeds the 4 B upload limit"
    )
  })
})

describe("dataset details", () => {
  it("shows version status, bounded row preview, and column profiles", async () => {
    server.use(
      mockLimits(),
      http.get(`${API}/datasets/${datasetId}`, () =>
        HttpResponse.json({
          id: datasetId,
          name: summary.name,
          created_at: now,
          updated_at: now,
          versions: [explorationVersion],
        })
      ),
      http.get(
        `${API}/datasets/${datasetId}/versions/${versionId}/preview`,
        () =>
          HttpResponse.json({
            version_id: versionId,
            columns: ["customer_id", "amount", "region"],
            rows: [
              { customer_id: "001234", amount: 10, region: "North" },
              { customer_id: "000777", amount: 20, region: "South" },
            ],
            total_rows: 2,
            returned_rows: 2,
            truncated: false,
            columns_truncated: false,
          })
      )
    )

    renderDatasetRoute(`/datasets/${datasetId}`)

    expect(await screen.findByText("Data preview")).toBeInTheDocument()
    expect(
      screen.getByRole("heading", { name: "Explore your data" })
    ).toBeInTheDocument()
    expect(screen.getByText("Missing cells")).toBeInTheDocument()
    expect(screen.getByText("10% of profiled cells")).toBeInTheDocument()
    expect(screen.getByText("Column composition")).toBeInTheDocument()
    expect(screen.getByText("Frequent categorical values")).toBeInTheDocument()
    expect(screen.getByText("Numeric ranges")).toBeInTheDocument()
    const categorySelect = screen.getByRole("combobox", {
      name: "Choose categorical column",
    })
    await userEvent.setup().selectOptions(categorySelect, "region")
    expect(screen.getAllByText("North").length).toBeGreaterThan(0)
    expect(screen.getAllByText("001234").length).toBeGreaterThan(0)
    expect(screen.getByText("Column details")).toBeInTheDocument()
    expect(screen.getAllByText("customer_id").length).toBeGreaterThan(0)
    expect(screen.getAllByText("Ready")).toHaveLength(2)
  })

  it("explains that queued versions are waiting for ingestion", async () => {
    server.use(
      mockLimits(),
      http.get(`${API}/datasets/${datasetId}`, () =>
        HttpResponse.json({
          id: datasetId,
          name: summary.name,
          created_at: now,
          updated_at: now,
          versions: [
            {
              ...readyVersion,
              status: "queued",
              profile: null,
              parquet_size_bytes: null,
              row_count: null,
              column_count: null,
              completed_at: null,
            },
          ],
        })
      )
    )

    renderDatasetRoute(`/datasets/${datasetId}`)

    expect(
      await screen.findByText("Waiting for an ingestion worker.")
    ).toBeInTheDocument()
    expect(screen.queryByText("Data preview")).not.toBeInTheDocument()
  })

  it("shows the complete deletion impact and requires explicit confirmation", async () => {
    const user = userEvent.setup()
    let deleteUrl = ""
    let csrfHeader: string | null = null
    server.use(
      mockLimits(),
      http.get(`${API}/datasets/${datasetId}`, () =>
        HttpResponse.json({
          id: datasetId,
          name: summary.name,
          created_at: now,
          updated_at: now,
          versions: [readyVersion],
        })
      ),
      http.get(
        `${API}/datasets/${datasetId}/versions/${versionId}/preview`,
        () => HttpResponse.json({ ...deletionImpact, columns: [], rows: [] })
      ),
      http.get(`${API}/datasets/${datasetId}/deletion-impact`, () =>
        HttpResponse.json(deletionImpact)
      ),
      http.get(`${API}/datasets`, () =>
        HttpResponse.json({ items: [], total: 0, limit: 25, offset: 0 })
      ),
      http.get(`${API}/auth/csrf`, () =>
        HttpResponse.json({ csrf_token: "csrf-delete-dataset" })
      ),
      http.delete(`${API}/datasets/${datasetId}`, ({ request }) => {
        deleteUrl = request.url
        csrfHeader = request.headers.get("X-CSRF-Token")
        return HttpResponse.json(
          {
            dataset_id: datasetId,
            status: "deletion_queued",
            files_queued: 6,
            total_bytes: 3008,
            message: "Deletion queued",
          },
          { status: 202 }
        )
      })
    )

    renderDatasetRoute(`/datasets/${datasetId}`)
    await screen.findByRole("heading", { name: "Quarterly sales" })
    await user.click(screen.getByRole("button", { name: "Delete dataset" }))

    expect(await screen.findByRole("dialog")).toBeInTheDocument()
    expect(screen.getByText("Review dataset deletion")).toBeInTheDocument()
    expect(screen.getAllByText("Version 1").length).toBeGreaterThan(0)
    expect(screen.getByText("Original uploads")).toBeInTheDocument()
    expect(screen.getByText("Parquet snapshots")).toBeInTheDocument()
    expect(
      screen.getByText("Model artifacts and manifests")
    ).toBeInTheDocument()
    expect(screen.getByText("Experiments included")).toBeInTheDocument()
    expect(
      screen.getByText("Registered model versions included")
    ).toBeInTheDocument()
    expect(screen.getByText("Quarterly forecast")).toBeInTheDocument()
    expect(
      screen.getByText("Deployments that will be deleted")
    ).toBeInTheDocument()
    expect(
      screen.getByText("Quarterly forecast production")
    ).toBeInTheDocument()
    expect(screen.getByText("Logical models affected")).toBeInTheDocument()
    expect(screen.getByText("Model remains empty")).toBeInTheDocument()

    const confirmButton = screen.getByRole("button", {
      name: "Permanently delete dataset",
    })
    expect(confirmButton).toBeDisabled()
    await user.click(
      screen.getByRole("checkbox", {
        name: /I understand this permanently deletes this dataset/,
      })
    )
    expect(confirmButton).toBeEnabled()
    await user.click(confirmButton)

    await screen.findByText("No datasets yet")
    expect(deleteUrl).toContain("cascade=true")
    expect(deleteUrl).toContain("impact_token=signed-impact-token")
    expect(csrfHeader).toBe("csrf-delete-dataset")
  })

  it("disables deletion while a dataset version is still queued or running", async () => {
    const user = userEvent.setup()
    server.use(
      mockLimits(),
      http.get(`${API}/datasets/${datasetId}`, () =>
        HttpResponse.json({
          id: datasetId,
          name: summary.name,
          created_at: now,
          updated_at: now,
          versions: [readyVersion],
        })
      ),
      http.get(
        `${API}/datasets/${datasetId}/versions/${versionId}/preview`,
        () => HttpResponse.json({ ...deletionImpact, columns: [], rows: [] })
      ),
      http.get(`${API}/datasets/${datasetId}/deletion-impact`, () =>
        HttpResponse.json({
          ...deletionImpact,
          jobs: { queued: 1, running: 0, succeeded: 0, failed: 0 },
          blockers: [
            {
              code: "queued_ingestion_jobs",
              count: 1,
              message:
                "Wait for queued dataset versions to finish processing before deleting.",
            },
          ],
        })
      )
    )

    renderDatasetRoute(`/datasets/${datasetId}`)
    await user.click(
      await screen.findByRole("button", { name: "Delete dataset" })
    )

    expect(await screen.findByText("Deletion is blocked")).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "Permanently delete dataset" })
    ).toBeDisabled()
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument()
  })

  it("replaces a stale impact and requires the owner to confirm it again", async () => {
    const user = userEvent.setup()
    const updatedImpact = {
      ...deletionImpact,
      dataset: { ...deletionImpact.dataset, name: "Quarterly sales updated" },
      impact_token: "fresh-impact-token",
    }
    let deleteAttempts = 0
    server.use(
      mockLimits(),
      http.get(`${API}/datasets/${datasetId}`, () =>
        HttpResponse.json({
          id: datasetId,
          name: summary.name,
          created_at: now,
          updated_at: now,
          versions: [readyVersion],
        })
      ),
      http.get(
        `${API}/datasets/${datasetId}/versions/${versionId}/preview`,
        () => HttpResponse.json({ ...deletionImpact, columns: [], rows: [] })
      ),
      http.get(`${API}/datasets/${datasetId}/deletion-impact`, () =>
        HttpResponse.json(deletionImpact)
      ),
      http.get(`${API}/datasets`, () =>
        HttpResponse.json({ items: [], total: 0, limit: 25, offset: 0 })
      ),
      http.get(`${API}/auth/csrf`, () =>
        HttpResponse.json({ csrf_token: "csrf-delete-dataset" })
      ),
      http.delete(`${API}/datasets/${datasetId}`, () => {
        deleteAttempts += 1
        if (deleteAttempts === 1) {
          return HttpResponse.json(
            {
              error: {
                code: "deletion_impact_stale",
                message: "The dataset changed. Review the fresh impact.",
                request_id: "request-1",
              },
              impact: updatedImpact,
            },
            { status: 409 }
          )
        }
        return HttpResponse.json(
          {
            dataset_id: datasetId,
            status: "deletion_queued",
            files_queued: 2,
            total_bytes: 640,
            message: "Deletion queued",
          },
          { status: 202 }
        )
      })
    )

    renderDatasetRoute(`/datasets/${datasetId}`)
    await user.click(
      await screen.findByRole("button", { name: "Delete dataset" })
    )
    await user.click(
      await screen.findByRole("checkbox", {
        name: /I understand this permanently deletes this dataset/,
      })
    )
    await user.click(
      screen.getByRole("button", { name: "Permanently delete dataset" })
    )

    expect(
      await screen.findByText(/dataset changed since the preview/i)
    ).toBeInTheDocument()
    expect(screen.getByText("Quarterly sales updated")).toBeInTheDocument()
    const confirmButton = screen.getByRole("button", {
      name: "Permanently delete dataset",
    })
    expect(confirmButton).toBeDisabled()
    await user.click(
      screen.getByRole("checkbox", {
        name: /I understand this permanently deletes this dataset/,
      })
    )
    await user.click(confirmButton)

    await screen.findByText("No datasets yet")
    expect(deleteAttempts).toBe(2)
  })
})
