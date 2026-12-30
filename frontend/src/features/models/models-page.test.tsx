import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { http, HttpResponse } from "msw"
import { createMemoryRouter, RouterProvider } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import { ModelDetailPage, ModelsPage } from "@/features/models/models-page"
import { server } from "@/test/server"

const API = "http://localhost/api"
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
    created_at: `2026-12-${String(28 + versionNumber - 1).padStart(2, "0")}T10:00:00Z`,
  }
}

const firstVersion = makeVersion(firstVersionId, 1, firstRunId)
const secondVersion = makeVersion(secondVersionId, 2, secondRunId)

const jobs = [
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

function renderModels(initialPath = "/models") {
  const router = createMemoryRouter(
    [
      { path: "/models", element: <ModelsPage /> },
      { path: "/models/:modelId", element: <ModelDetailPage /> },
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

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe("model registry", () => {
  it("lists registered models and opens their version history", async () => {
    server.use(
      http.get(API + "/models", () =>
        HttpResponse.json({ items: [model], total: 1, limit: 50, offset: 0 })
      )
    )

    renderModels()

    expect(
      await screen.findByText("Customer Conversion Model")
    ).toBeInTheDocument()
    expect(screen.getByText("1 version")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: /Open model/ })).toHaveAttribute(
      "href",
      `/models/${modelId}`
    )
  })

  it("registers a successful run, appends a version and downloads the verified bundle", async () => {
    const user = userEvent.setup()
    let versions = [firstVersion]
    let createPayload: Record<string, unknown> | undefined
    let appendedPayload: Record<string, unknown> | undefined
    let bundleRequested = false

    server.use(
      http.get(API + "/models", () =>
        HttpResponse.json({ items: [model], total: 1, limit: 50, offset: 0 })
      ),
      http.get(API + "/models/" + modelId, () => HttpResponse.json(model)),
      http.get(API + "/models/" + modelId + "/versions", () =>
        HttpResponse.json({
          items: versions,
          total: versions.length,
          limit: 100,
          offset: 0,
        })
      ),
      http.get(API + "/training-jobs", () =>
        HttpResponse.json({
          items: jobs,
          total: jobs.length,
          limit: 100,
          offset: 0,
        })
      ),
      http.post(API + "/models", async ({ request }) => {
        createPayload = (await request.json()) as Record<string, unknown>
        return HttpResponse.json(
          { model, version: firstVersion },
          { status: 201 }
        )
      }),
      http.post(
        API + "/models/" + modelId + "/versions",
        async ({ request }) => {
          appendedPayload = (await request.json()) as Record<string, unknown>
          versions = [secondVersion, firstVersion]
          return HttpResponse.json(
            {
              model: { ...model, version_count: 2, latest_version_number: 2 },
              version: secondVersion,
            },
            { status: 201 }
          )
        }
      ),
      http.get(/\/models\/[^/]+\/versions\/[^/]+\/bundle$/, () => {
        bundleRequested = true
        return new HttpResponse(new Uint8Array([80, 75, 3, 4]), {
          headers: {
            "Content-Type": "application/zip",
            "Content-Disposition":
              'attachment; filename="customer-conversion-model-v1.zip"',
            "Cache-Control": "private, no-store",
          },
        })
      })
    )

    renderModels()
    await user.click(
      await screen.findByRole("button", { name: "Register a model" })
    )
    await user.type(
      await screen.findByLabelText("Model name"),
      "Customer Conversion Model"
    )
    await user.type(
      screen.getByLabelText(/Description/),
      "Predicts conversion outcomes"
    )
    await user.click(screen.getByRole("button", { name: "Register model" }))

    expect(
      await screen.findByRole("heading", { name: "Version history" })
    ).toBeInTheDocument()
    expect(createPayload).toMatchObject({
      name: "Customer Conversion Model",
      description: "Predicts conversion outcomes",
      source_training_job_id: firstRunId,
    })
    expect(screen.getByText("0.92")).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Add version" }))
    const appendDialog = await screen.findByRole("dialog", {
      name: "Add a model version",
    })
    expect(appendDialog).toBeInTheDocument()
    await user.click(
      within(appendDialog).getByRole("button", { name: "Add version" })
    )
    await waitFor(() =>
      expect(appendedPayload).toEqual({ source_training_job_id: secondRunId })
    )
    expect(await screen.findByText("Version 2")).toBeInTheDocument()

    const URLWithBlob = Object.assign(class URLWithBlob extends URL {}, {
      createObjectURL: vi.fn(() => "blob:model-bundle"),
      revokeObjectURL: vi.fn(),
    })
    vi.stubGlobal("URL", URLWithBlob)
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {})
    await user.click(
      screen.getAllByRole("button", { name: "Download bundle" })[0]
    )
    await waitFor(() => expect(bundleRequested).toBe(true))
    expect(clickSpy).toHaveBeenCalled()
  })

  it("previews and confirms deletion of one immutable version while retaining its model", async () => {
    const user = userEvent.setup()
    let deleteUrl = ""
    let csrfHeader: string | null = null
    let currentVersions = [firstVersion]
    const impact = {
      resource_type: "model_version",
      resource: {
        id: firstVersionId,
        model_id: modelId,
        model_name: model.name,
        version_number: 1,
      },
      dataset: null,
      experiments: [
        {
          id: firstRunId,
          status: "succeeded",
          algorithm_id: "logistic_regression",
          task_type: "classification",
          will_be_deleted: false,
        },
      ],
      models: [
        {
          id: modelId,
          name: model.name,
          version_count: 1,
          versions_removed: 1,
          versions_remaining: 0,
          will_be_empty: true,
          will_be_deleted: false,
        },
      ],
      model_versions: [
        {
          id: firstVersionId,
          model_id: modelId,
          model_name: model.name,
          version_number: 1,
          algorithm_id: "logistic_regression",
          task_type: "classification",
          artifact_size_bytes: 4096,
          manifest_size_bytes: 512,
        },
      ],
      deployments: [
        {
          id: "99999999-9999-4999-8999-999999999999",
          name: "Conversion production",
          status: "inactive",
          model_version_id: firstVersionId,
          model_name: model.name,
          version_number: 1,
          will_be_deleted: true,
        },
      ],
      files_by_kind: [
        { kind: "model_artifact", file_count: 2, total_bytes: 4608 },
        { kind: "raw_upload", file_count: 0, total_bytes: 0 },
        { kind: "parquet_snapshot", file_count: 0, total_bytes: 0 },
      ],
      total_file_count: 2,
      total_bytes: 4608,
      blockers: [],
      impact_token: "signed-version-token",
      expires_at: "2026-12-30T12:05:00Z",
    }
    server.use(
      http.get(API + "/models/" + modelId, () => HttpResponse.json(model)),
      http.get(API + "/models/" + modelId + "/versions", () =>
        HttpResponse.json({
          items: currentVersions,
          total: currentVersions.length,
          limit: 100,
          offset: 0,
        })
      ),
      http.get(
        API +
          "/models/" +
          modelId +
          "/versions/" +
          firstVersionId +
          "/deletion-impact",
        () => HttpResponse.json(impact)
      ),
      http.get(API + "/auth/csrf", () =>
        HttpResponse.json({ csrf_token: "csrf-version-delete" })
      ),
      http.delete(
        API + "/models/" + modelId + "/versions/" + firstVersionId,
        ({ request }) => {
          deleteUrl = request.url
          csrfHeader = request.headers.get("X-CSRF-Token")
          currentVersions = []
          return HttpResponse.json(
            {
              resource_id: firstVersionId,
              resource_type: "model_version",
              status: "deletion_queued",
              files_queued: 2,
              total_bytes: 4608,
              message: "Version deleted",
            },
            { status: 202 }
          )
        }
      )
    )

    renderModels(`/models/${modelId}`)
    await user.click(
      await screen.findByRole("button", { name: "Delete model version 1" })
    )
    const dialog = await screen.findByRole("dialog", {
      name: "Review version deletion",
    })
    expect(within(dialog).getByText("Model remains empty")).toBeInTheDocument()
    expect(within(dialog).getByText("Deployments affected")).toBeInTheDocument()
    expect(
      within(dialog).getByText("Conversion production")
    ).toBeInTheDocument()
    expect(
      within(dialog).getByText("Training run retained")
    ).toBeInTheDocument()
    const confirmButton = within(dialog).getByRole("button", {
      name: "Permanently delete",
    })
    expect(confirmButton).toBeDisabled()
    await user.click(
      within(dialog).getByRole("checkbox", {
        name: /I understand this permanently deletes the selected resource/,
      })
    )
    await user.click(confirmButton)

    await waitFor(() =>
      expect(deleteUrl).toContain("impact_token=signed-version-token")
    )
    expect(deleteUrl).toContain("cascade=true")
    expect(csrfHeader).toBe("csrf-version-delete")
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
  })
})
