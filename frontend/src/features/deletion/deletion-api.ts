import { apiClient, getApiResponsePayload } from "@/lib/api/client"
import {
  ApiError,
  CsrfRetryRequiredError,
  ensureCsrfToken,
  refreshCsrfToken,
} from "@/features/auth/auth-api"
import { clearCsrfToken } from "@/lib/api/csrf-token"
import type { components } from "@/lib/api/schema"

export type ResourceDeletionImpact =
  components["schemas"]["ResourceDeletionImpactResponse"]
export type ResourceDeletionResponse =
  components["schemas"]["ResourceDeletionResponse"]

type ErrorPayload = {
  error?: {
    code?: string
    message?: string
    request_id?: string
  }
  impact?: ResourceDeletionImpact
}

export class ResourceDeletionError extends ApiError {
  readonly impact?: ResourceDeletionImpact

  constructor(
    status: number,
    code: string,
    message: string,
    requestId?: string,
    impact?: ResourceDeletionImpact
  ) {
    super(status, code, message, requestId)
    this.name = "ResourceDeletionError"
    this.impact = impact
  }
}

function unwrap<T>(data: T | undefined, response: Response): T {
  if (!response.ok) {
    const error = getApiResponsePayload(response) as ErrorPayload | undefined
    throw new ApiError(
      response.status,
      error?.error?.code ?? "request_failed",
      error?.error?.message ?? "The deletion impact could not be loaded.",
      error?.error?.request_id
    )
  }
  if (data === undefined) throw new Error("The API returned an empty response.")
  return data
}

export async function getExperimentDeletionImpact(jobId: string) {
  const result = await apiClient.GET("/experiments/{job_id}/deletion-impact", {
    params: { path: { job_id: jobId } },
  })
  return unwrap(result.data, result.response)
}

export async function getModelDeletionImpact(modelId: string) {
  const result = await apiClient.GET("/models/{model_id}/deletion-impact", {
    params: { path: { model_id: modelId } },
  })
  return unwrap(result.data, result.response)
}

export async function getModelVersionDeletionImpact(
  modelId: string,
  versionId: string
) {
  const result = await apiClient.GET(
    "/models/{model_id}/versions/{version_id}/deletion-impact",
    { params: { path: { model_id: modelId, version_id: versionId } } }
  )
  return unwrap(result.data, result.response)
}

async function confirmDeletion(
  path: string,
  impactToken: string
): Promise<ResourceDeletionResponse> {
  const csrfToken = await ensureCsrfToken()
  const query = new URLSearchParams({
    cascade: "true",
    impact_token: impactToken,
  })
  const apiBase =
    import.meta.env.MODE === "test" ? "http://localhost/api" : "/api"
  const response = await fetch(`${apiBase}${path}?${query.toString()}`, {
    method: "DELETE",
    credentials: "same-origin",
    headers: { "X-CSRF-Token": csrfToken },
  })
  const payload = (await response.json().catch(() => null)) as
    (ErrorPayload & Partial<ResourceDeletionResponse>) | null

  if (!response.ok) {
    const error = payload?.error
    if (response.status === 401) {
      clearCsrfToken()
      if (typeof window !== "undefined") {
        window.dispatchEvent(new Event("mccarthy:session-expired"))
      }
    }
    if (response.status === 403 && error?.code === "csrf_invalid") {
      await refreshCsrfToken()
      throw new CsrfRetryRequiredError()
    }
    throw new ResourceDeletionError(
      response.status,
      error?.code ?? "request_failed",
      error?.message ?? "The resource could not be deleted. Please try again.",
      error?.request_id,
      payload?.impact
    )
  }

  if (
    payload?.status !== "deletion_queued" ||
    typeof payload.resource_id !== "string" ||
    typeof payload.resource_type !== "string" ||
    typeof payload.files_queued !== "number" ||
    typeof payload.total_bytes !== "number" ||
    typeof payload.message !== "string"
  ) {
    throw new Error("The API returned an invalid resource deletion response.")
  }
  return payload as ResourceDeletionResponse
}

export function deleteExperiment(jobId: string, impactToken: string) {
  return confirmDeletion(
    `/experiments/${encodeURIComponent(jobId)}`,
    impactToken
  )
}

export function deleteModel(modelId: string, impactToken: string) {
  return confirmDeletion(`/models/${encodeURIComponent(modelId)}`, impactToken)
}

export function deleteModelVersion(
  modelId: string,
  versionId: string,
  impactToken: string
) {
  return confirmDeletion(
    `/models/${encodeURIComponent(modelId)}/versions/${encodeURIComponent(versionId)}`,
    impactToken
  )
}

export function resourceDeletionErrorMessage(error: unknown): string {
  if (error instanceof CsrfRetryRequiredError) return error.message
  if (error instanceof ApiError) {
    const messages: Record<string, string> = {
      deletion_impact_stale:
        "The resource changed since the preview. Review the refreshed impact before confirming again.",
      experiment_delete_blocked:
        "This experiment is still queued or running. Finish or cancel it before deleting.",
      cascade_confirmation_required:
        "Review the deletion impact and explicitly confirm the cascade before deleting.",
    }
    return messages[error.code] ?? error.message
  }
  return error instanceof Error
    ? error.message
    : "The resource could not be deleted. Please try again."
}
