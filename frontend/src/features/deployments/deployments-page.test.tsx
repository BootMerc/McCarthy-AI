import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { http, HttpResponse } from "msw"
import { createMemoryRouter, RouterProvider } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import {
  DeploymentDetailPage,
  DeploymentsPage,
} from "@/features/deployments/deployments-page"
import type {
  Deployment,
  DeploymentAPIKey,
} from "@/features/deployments/deployments-api"
import { server } from "@/test/server"

const API = "http://localhost/api"
const deploymentId = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
const modelId = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
const modelVersionId = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
const datasetId = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
const datasetVersionId = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"
const keyId = "ffffffff-ffff-4fff-8fff-ffffffffffff"
const now = "2026-12-30T12:00:00Z"

const model = {
  id: modelId,
  name: "Customer Conversion Model",
  description: "Predicts whether a customer converts.",
  created_at: now,
  updated_at: now,
  version_count: 1,
  latest_version_number: 1,
}

const modelVersion = {
  id: modelVersionId,
  model_id: modelId,
  version_number: 1,
  source_training_job_id: "12121212-1212-4212-8212-121212121212",
  dataset_id: datasetId,
  dataset_version_id: datasetVersionId,
  dataset_name: "Retail outcomes",
  dataset_version_number: 2,
  task_type: "classification",
  algorithm_id: "logistic_regression",
  matrix_format: "dense",
  algorithm_parameters: { C: 1 },
  experiment_config: {
    task_type: "classification",
    target_column: "converted",
    features: [
      { column: "amount", missing_strategy: "mean" },
      { column: "region", missing_strategy: "most_frequent" },
    ],
  },
  evaluation_snapshot: {},
  artifact_size_bytes: 4096,
  artifact_sha256: "a".repeat(64),
  manifest_size_bytes: 512,
  manifest_metadata: {
    schema_version: 1,
    format: "skops",
    library_versions: {},
  },
  created_at: now,
}

const dataset = {
  id: datasetId,
  name: "Retail outcomes",
  created_at: now,
  updated_at: now,
  versions: [
    {
      id: datasetVersionId,
      version_number: 2,
      original_filename: "retail.csv",
      source_format: "csv",
      raw_size_bytes: 128,
      parquet_size_bytes: 512,
      status: "ready",
      row_count: 80,
      column_count: 3,
      profile: {
        columns: [
          {
            name: "amount",
            type: "float",
            null_count: 0,
            distinct_count: 20,
            distinct_count_lower_bound: 20,
            examples: ["12.5", "15.0"],
          },
          {
            name: "region",
            type: "string",
            null_count: 0,
            distinct_count: 3,
            distinct_count_lower_bound: 3,
            examples: ["north", "south"],
          },
          {
            name: "converted",
            type: "string",
            null_count: 0,
            distinct_count: 2,
            distinct_count_lower_bound: 2,
            examples: ["yes", "no"],
          },
        ],
      },
      error_code: null,
      created_at: now,
      completed_at: now,
    },
  ],
}

const inactiveDeployment = {
  id: deploymentId,
  model_id: modelId,
  model_name: model.name,
  model_version_id: modelVersionId,
  model_version_number: 1,
  name: "Customer conversion production",
  status: "inactive" as const,
  created_at: now,
  updated_at: now,
  activated_at: null,
  deactivated_at: null,
}

const initialKey = {
  id: keyId,
  label: "Production worker",
  prefix: "a1b2c3d4e5f6a7b8",
  status: "active" as const,
  created_at: now,
  expires_at: null,
  revoked_at: null,
  rotated_from_id: null,
}

function renderDeployments(initialPath = "/deployments") {
  const router = createMemoryRouter(
    [
      { path: "/deployments", element: <DeploymentsPage /> },
      {
        path: "/deployments/:deploymentId",
        element: <DeploymentDetailPage />,
      },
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

function installDetailHandlers(options?: {
  initialStatus?: "inactive" | "active"
  keys?: DeploymentAPIKey[]
}) {
  let currentDeployment: Deployment = {
    ...inactiveDeployment,
    status: options?.initialStatus ?? "inactive",
    activated_at: options?.initialStatus === "active" ? now : null,
  }
  let keys: DeploymentAPIKey[] = [...(options?.keys ?? [])]
  let keyCounter = 0
  let activationCount = 0
  let deactivationCount = 0
  let createdKeyPayload: Record<string, unknown> | undefined

  server.use(
    http.get(API + "/deployments/" + deploymentId, () =>
      HttpResponse.json(currentDeployment)
    ),
    http.get(API + "/deployments/" + deploymentId + "/api-keys", () =>
      HttpResponse.json({
        items: keys,
        total: keys.length,
        limit: 100,
        offset: 0,
      })
    ),
    http.get(API + "/models/" + modelId + "/versions", () =>
      HttpResponse.json({
        items: [modelVersion],
        total: 1,
        limit: 100,
        offset: 0,
      })
    ),
    http.get(API + "/datasets/" + datasetId, () => HttpResponse.json(dataset)),
    http.post(API + "/deployments/" + deploymentId + "/activate", () => {
      activationCount += 1
      currentDeployment = {
        ...currentDeployment,
        status: "active",
        activated_at: now,
        deactivated_at: null,
        updated_at: now,
      }
      return HttpResponse.json(currentDeployment)
    }),
    http.post(API + "/deployments/" + deploymentId + "/deactivate", () => {
      deactivationCount += 1
      currentDeployment = {
        ...currentDeployment,
        status: "inactive",
        deactivated_at: now,
        updated_at: now,
      }
      return HttpResponse.json(currentDeployment)
    }),
    http.post(
      API + "/deployments/" + deploymentId + "/api-keys",
      async ({ request }) => {
        createdKeyPayload = (await request.json()) as Record<string, unknown>
        keyCounter += 1
        const created = {
          ...initialKey,
          id: `99999999-9999-4999-8999-${String(keyCounter).padStart(12, "0")}`,
          label: String(createdKeyPayload.label),
          prefix: "1234567890abcdef",
          key: "mk_1234567890abcdef_CREATED_SECRET",
        }
        const safeCreated: DeploymentAPIKey = {
          id: created.id,
          label: created.label,
          prefix: created.prefix,
          status: created.status,
          created_at: created.created_at,
          expires_at: created.expires_at,
          revoked_at: created.revoked_at,
          rotated_from_id: created.rotated_from_id,
        }
        keys = [safeCreated, ...keys]
        return HttpResponse.json(created, { status: 201 })
      }
    ),
    http.post(
      API + "/deployments/" + deploymentId + "/api-keys/" + keyId + "/rotate",
      () => {
        const rotated = {
          ...initialKey,
          id: "88888888-8888-4888-8888-888888888888",
          label: initialKey.label,
          prefix: "fedcba0987654321",
          key: "mk_fedcba0987654321_ROTATED_SECRET", // gitleaks:allow — deterministic test fixture, not a real key
          rotated_from_id: keyId,
        }
        const safeRotated: DeploymentAPIKey = {
          id: rotated.id,
          label: rotated.label,
          prefix: rotated.prefix,
          status: rotated.status,
          created_at: rotated.created_at,
          expires_at: rotated.expires_at,
          revoked_at: rotated.revoked_at,
          rotated_from_id: rotated.rotated_from_id,
        }
        keys = [
          safeRotated,
          { ...initialKey, status: "grace", expires_at: now },
        ]
        return HttpResponse.json(rotated, { status: 201 })
      }
    ),
    http.post(
      API + "/deployments/" + deploymentId + "/api-keys/" + keyId + "/revoke",
      () => {
        keys = keys.map((key) =>
          key.id === keyId
            ? { ...key, status: "revoked" as const, revoked_at: now }
            : key
        )
        return HttpResponse.json(keys.find((key) => key.id === keyId))
      }
    )
  )

  return {
    getActivationCount: () => activationCount,
    getDeactivationCount: () => deactivationCount,
    getCreatedKeyPayload: () => createdKeyPayload,
  }
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe("deployment management", () => {
  it("creates an inactive deployment from a registered immutable model version", async () => {
    const user = userEvent.setup()
    let createPayload: Record<string, unknown> | undefined
    server.use(
      http.get(API + "/deployments", () =>
        HttpResponse.json({ items: [], total: 0, limit: 100, offset: 0 })
      ),
      http.get(API + "/models", () =>
        HttpResponse.json({ items: [model], total: 1, limit: 100, offset: 0 })
      ),
      http.get(API + "/models/" + modelId + "/versions", () =>
        HttpResponse.json({
          items: [modelVersion],
          total: 1,
          limit: 100,
          offset: 0,
        })
      ),
      http.post(API + "/deployments", async ({ request }) => {
        createPayload = (await request.json()) as Record<string, unknown>
        return HttpResponse.json(inactiveDeployment, { status: 201 })
      }),
      http.get(API + "/deployments/" + deploymentId, () =>
        HttpResponse.json(inactiveDeployment)
      ),
      http.get(API + "/deployments/" + deploymentId + "/api-keys", () =>
        HttpResponse.json({ items: [], total: 0, limit: 100, offset: 0 })
      ),
      http.get(API + "/datasets/" + datasetId, () => HttpResponse.json(dataset))
    )

    renderDeployments()
    expect(await screen.findByText("No deployments yet")).toBeInTheDocument()
    await user.click(
      screen.getAllByRole("button", { name: "Create deployment" })[0]
    )
    const dialog = await screen.findByRole("dialog", {
      name: "Create deployment",
    })
    expect(within(dialog).getByLabelText("Registered model")).toHaveValue(
      modelId
    )
    expect(
      await within(dialog).findByLabelText("Immutable model version")
    ).toHaveValue(modelVersionId)
    await user.type(
      within(dialog).getByLabelText("Deployment name"),
      "Customer conversion production"
    )
    await user.click(
      within(dialog).getByRole("button", { name: "Create inactive deployment" })
    )

    expect(
      await screen.findByRole("heading", {
        name: "Customer conversion production",
      })
    ).toBeInTheDocument()
    expect(createPayload).toEqual({
      model_version_id: modelVersionId,
      name: "Customer conversion production",
    })
    expect(
      screen.getByText("inactive", { selector: "span" })
    ).toBeInTheDocument()
  })

  it("manages activation, one-time API-key reveals, rotation, revocation and prediction guidance", async () => {
    const user = userEvent.setup()
    const lifecycle = installDetailHandlers({ keys: [initialKey] })
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal("navigator", { clipboard: { writeText } })

    renderDeployments(`/deployments/${deploymentId}`)

    expect(
      await screen.findByRole("heading", { name: inactiveDeployment.name })
    ).toBeInTheDocument()
    expect(
      await screen.findByText("amount", { selector: "p" })
    ).toBeInTheDocument()
    expect(screen.getByText("number | null")).toBeInTheDocument()
    expect(screen.getByText("string | null")).toBeInTheDocument()
    expect(
      screen.getAllByText(
        new RegExp(`/api/v1/deployments/${deploymentId}/predict`)
      )
    ).toHaveLength(2)
    expect(screen.getByText(/"amount": 0/)).toBeInTheDocument()
    expect(screen.getByText(/"region": "example"/)).toBeInTheDocument()

    await user.click(
      screen.getByRole("button", { name: "Activate deployment" })
    )
    await waitFor(() => expect(lifecycle.getActivationCount()).toBe(1))
    expect(
      await screen.findByRole("button", { name: "Deactivate" })
    ).toBeInTheDocument()

    await user.click(await screen.findByRole("button", { name: "Rotate" }))
    expect(
      await screen.findByText("mk_fedcba0987654321_ROTATED_SECRET")
    ).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Done — hide secret" }))
    expect(
      screen.queryByText("mk_fedcba0987654321_ROTATED_SECRET")
    ).not.toBeInTheDocument()

    await user.click(screen.getAllByRole("button", { name: "Revoke" })[1])
    expect(await screen.findByText("Revoke this key?")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Confirm" }))
    expect(
      await screen.findByText("revoked", { selector: "span" })
    ).toBeInTheDocument()

    await user.clear(screen.getByLabelText("Key label"))
    await user.type(screen.getByLabelText("Key label"), "Integration worker")
    await user.click(screen.getByRole("button", { name: "Create key" }))
    expect(
      await screen.findByText("mk_1234567890abcdef_CREATED_SECRET")
    ).toBeInTheDocument()
    expect(lifecycle.getCreatedKeyPayload()).toEqual({
      label: "Integration worker",
    })
    await user.click(screen.getByRole("button", { name: "Copy key" }))
    expect(writeText).toHaveBeenCalledWith("mk_1234567890abcdef_CREATED_SECRET")
    await user.click(screen.getByRole("button", { name: "Done — hide secret" }))
    expect(
      screen.queryByText("mk_1234567890abcdef_CREATED_SECRET")
    ).not.toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Deactivate" }))
    await waitFor(() => expect(lifecycle.getDeactivationCount()).toBe(1))
    expect(
      await screen.findByRole("button", { name: "Activate deployment" })
    ).toBeInTheDocument()
  })
})
