import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { http, HttpResponse } from "msw"
import { createMemoryRouter, RouterProvider } from "react-router"
import { describe, expect, it } from "vitest"

import { ExperimentsPage } from "@/features/experiments/experiments-page"
import { server } from "@/test/server"

const API = "http://localhost/api"
const jobId = "5ec4d9d3-8abf-4fe8-bc59-4e7ef7ab2930"

describe("experiments landing page", () => {
  it("shows an empty history and keeps comparison disabled until runs exist", async () => {
    server.use(
      http.get(API + "/training-jobs", () =>
        HttpResponse.json({ items: [], total: 0, limit: 25, offset: 0 })
      )
    )
    const router = createMemoryRouter(
      [{ path: "/experiments", element: <ExperimentsPage /> }],
      { initialEntries: ["/experiments"] }
    )
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    render(
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    )

    expect(await screen.findByText("No training runs yet")).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "Compare selected" })
    ).toBeDisabled()
  })

  it("lists recent owner training runs and links to their monitoring pages", async () => {
    server.use(
      http.get(API + "/training-jobs", () =>
        HttpResponse.json({
          items: [
            {
              id: jobId,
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
          ],
          total: 1,
          limit: 25,
          offset: 0,
        })
      )
    )
    const router = createMemoryRouter(
      [{ path: "/experiments", element: <ExperimentsPage /> }],
      { initialEntries: ["/experiments"] }
    )
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    render(
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    )

    expect(
      await screen.findByRole("link", { name: /Logistic Regression/ })
    ).toHaveAttribute("href", "/training-jobs/" + jobId)
    expect(
      screen.getByRole("link", { name: /Register model/ })
    ).toHaveAttribute("href", `/models?registerRun=${jobId}`)
    expect(screen.getByText("Artifact saved")).toBeInTheDocument()
    expect(screen.getByText("succeeded")).toBeInTheDocument()
  })

  it("previews the experiment cascade and requires signed confirmation", async () => {
    const user = userEvent.setup()
    let deleteUrl = ""
    let csrfHeader: string | null = null
    const impact = {
      resource_type: "experiment",
      resource: {
        id: jobId,
        status: "succeeded",
        algorithm_id: "logistic_regression",
      },
      dataset: {
        id: "66666666-6666-4666-8666-666666666666",
        name: "Retail data",
        version_number: 2,
      },
      experiments: [
        {
          id: jobId,
          status: "succeeded",
          task_type: "classification",
          algorithm_id: "logistic_regression",
          will_be_deleted: true,
        },
      ],
      models: [
        {
          id: "77777777-7777-4777-8777-777777777777",
          name: "Conversion model",
          versions_removed: 1,
          versions_remaining: 0,
          will_be_empty: true,
          will_be_deleted: false,
        },
      ],
      model_versions: [
        {
          id: "88888888-8888-4888-8888-888888888888",
          model_name: "Conversion model",
          version_number: 1,
          artifact_size_bytes: 4096,
          manifest_size_bytes: 512,
          algorithm_id: "logistic_regression",
          task_type: "classification",
        },
      ],
      deployments: [
        {
          id: "99999999-9999-4999-8999-999999999999",
          name: "Conversion production",
          status: "active",
          model_version_id: "88888888-8888-4888-8888-888888888888",
          model_name: "Conversion model",
          version_number: 1,
          will_be_deleted: true,
        },
      ],
      files_by_kind: [
        { kind: "model_artifact", file_count: 4, total_bytes: 9000 },
        { kind: "raw_upload", file_count: 0, total_bytes: 0 },
        { kind: "parquet_snapshot", file_count: 0, total_bytes: 0 },
      ],
      total_file_count: 4,
      total_bytes: 9000,
      blockers: [],
      impact_token: "signed-experiment-token",
      expires_at: "2026-12-30T12:05:00Z",
    }
    server.use(
      http.get(API + "/training-jobs", () =>
        HttpResponse.json({
          items: [
            {
              id: jobId,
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
          ],
          total: 1,
          limit: 25,
          offset: 0,
        })
      ),
      http.get(API + "/experiments/" + jobId + "/deletion-impact", () =>
        HttpResponse.json(impact)
      ),
      http.get(API + "/auth/csrf", () =>
        HttpResponse.json({ csrf_token: "csrf-experiment-delete" })
      ),
      http.delete(API + "/experiments/" + jobId, ({ request }) => {
        deleteUrl = request.url
        csrfHeader = request.headers.get("X-CSRF-Token")
        return HttpResponse.json(
          {
            resource_id: jobId,
            resource_type: "experiment",
            status: "deletion_queued",
            files_queued: 4,
            total_bytes: 9000,
            message: "Deletion queued",
          },
          { status: 202 }
        )
      })
    )

    const router = createMemoryRouter(
      [{ path: "/experiments", element: <ExperimentsPage /> }],
      { initialEntries: ["/experiments"] }
    )
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    render(
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    )

    await user.click(
      await screen.findByRole("button", {
        name: "Review deletion of Logistic Regression experiment",
      })
    )
    const dialog = await screen.findByRole("dialog", {
      name: "Review experiment deletion",
    })
    expect(within(dialog).getByText("Conversion model")).toBeInTheDocument()
    expect(within(dialog).getByText("Deployments affected")).toBeInTheDocument()
    expect(
      within(dialog).getByText("Conversion production")
    ).toBeInTheDocument()
    expect(within(dialog).getByText("Model remains empty")).toBeInTheDocument()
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
      expect(deleteUrl).toContain("impact_token=signed-experiment-token")
    )
    expect(deleteUrl).toContain("cascade=true")
    expect(csrfHeader).toBe("csrf-experiment-delete")
  })

  it("supports keyboard selection of up to four successful runs and explains incompatible selections", async () => {
    const user = userEvent.setup()
    const jobs = [
      "logistic_regression",
      "random_forest",
      "gradient_boosting",
      "decision_tree",
      "support_vector_machine",
      "knn",
    ].map((algorithm_id, index) => ({
      id: `5ec4d9d3-8abf-4fe8-bc59-4e7ef7ab29${String(index).padStart(2, "0")}`,
      status: index === 5 ? "running" : "succeeded",
      task_type: "classification",
      algorithm_id,
      matrix_format: "dense",
      artifact_available: true,
      artifact_size_bytes: 2048,
      created_at: "2026-12-26T03:00:00Z",
      started_at: "2026-12-26T03:00:05Z",
      completed_at: index === 5 ? null : "2026-12-26T03:00:10Z",
    }))
    let comparisonPayload: { job_ids: string[] } | undefined
    server.use(
      http.get(API + "/training-jobs", () =>
        HttpResponse.json({
          items: jobs,
          total: jobs.length,
          limit: 25,
          offset: 0,
        })
      ),
      http.post(API + "/training-jobs/compare", async ({ request }) => {
        comparisonPayload = (await request.json()) as { job_ids: string[] }
        return HttpResponse.json(
          {
            error: {
              code: "comparison_context_mismatch",
              message:
                "The selected runs do not share the same evaluation context: dataset version.",
              remedies: ["Select runs with the same dataset version."],
              request_id: "test-request",
            },
          },
          { status: 422 }
        )
      })
    )

    const router = createMemoryRouter(
      [{ path: "/experiments", element: <ExperimentsPage /> }],
      { initialEntries: ["/experiments"] }
    )
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    render(
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    )

    const compareButton = await screen.findByRole("button", {
      name: "Compare selected",
    })
    expect(compareButton).toBeDisabled()

    const first = await screen.findByRole("checkbox", {
      name: /Select Logistic Regression run created .* for comparison/,
    })
    first.focus()
    await user.keyboard(" ")
    expect(first).toBeChecked()
    await user.click(
      screen.getByRole("checkbox", {
        name: /Select Random Forest run created .* for comparison/,
      })
    )
    await user.click(
      screen.getByRole("checkbox", {
        name: /Select Gradient Boosting run created .* for comparison/,
      })
    )
    await user.click(
      screen.getByRole("checkbox", {
        name: /Select Decision Tree run created .* for comparison/,
      })
    )

    expect(compareButton).toBeEnabled()
    expect(
      screen.getByRole("checkbox", {
        name: /Select Support Vector Machine run created .* for comparison/,
      })
    ).toBeDisabled()
    expect(
      screen.getByRole("checkbox", {
        name: /Select Knn run created .* for comparison/,
      })
    ).toBeDisabled()

    await user.click(compareButton)
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /same dataset version with the same target and split settings/i
    )
    expect(comparisonPayload?.job_ids).toEqual(
      jobs.slice(0, 4).map((job) => job.id)
    )
  })
})
