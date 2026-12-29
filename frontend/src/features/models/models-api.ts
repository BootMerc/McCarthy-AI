import { apiClient, getApiResponsePayload } from "@/lib/api/client"
import { ApiError } from "@/features/auth/auth-api"
import type { components } from "@/lib/api/schema"

export type ModelSummary = components["schemas"]["ModelSummaryResponse"]
export type ModelVersion = components["schemas"]["ModelVersionResponse"]
export type ModelList = components["schemas"]["ModelListResponse"]
export type ModelVersionList = components["schemas"]["ModelVersionListResponse"]
export type ModelRegistration =
  components["schemas"]["ModelRegistrationResponse"]
export type TrainingJobList = components["schemas"]["TrainingJobListResponse"]

type ErrorPayload = {
  error?: {
    code?: string
    message?: string
    request_id?: string
  }
}

function unwrap<T>(data: T | undefined, response: Response): T {
  if (!response.ok) {
    const error = getApiResponsePayload(response) as ErrorPayload | undefined
    throw new ApiError(
      response.status,
      error?.error?.code ?? "request_failed",
      error?.error?.message ?? "The model request could not be completed.",
      error?.error?.request_id
    )
  }
  if (data === undefined) throw new Error("The API returned an empty response.")
  return data
}

export async function listModels(limit = 50, offset = 0): Promise<ModelList> {
  const result = await apiClient.GET("/models", {
    params: { query: { limit, offset } },
  })
  return unwrap(result.data, result.response)
}

export async function getModel(modelId: string): Promise<ModelSummary> {
  const result = await apiClient.GET("/models/{model_id}", {
    params: { path: { model_id: modelId } },
  })
  return unwrap(result.data, result.response)
}

export async function listModelVersions(
  modelId: string,
  limit = 100,
  offset = 0
): Promise<ModelVersionList> {
  const result = await apiClient.GET("/models/{model_id}/versions", {
    params: { path: { model_id: modelId }, query: { limit, offset } },
  })
  return unwrap(result.data, result.response)
}

export async function createModel(payload: {
  name: string
  description: string | null
  source_training_job_id: string
}): Promise<ModelRegistration> {
  const result = await apiClient.POST("/models", { body: payload })
  return unwrap(result.data, result.response)
}

export async function appendModelVersion(
  modelId: string,
  sourceTrainingJobId: string
): Promise<ModelRegistration> {
  const result = await apiClient.POST("/models/{model_id}/versions", {
    params: { path: { model_id: modelId } },
    body: { source_training_job_id: sourceTrainingJobId },
  })
  return unwrap(result.data, result.response)
}

export async function updateModel(
  modelId: string,
  payload: { name: string; description: string | null }
): Promise<ModelSummary> {
  const result = await apiClient.PATCH("/models/{model_id}", {
    params: { path: { model_id: modelId } },
    body: payload,
  })
  return unwrap(result.data, result.response)
}

export async function listRegisterableTrainingRuns(): Promise<TrainingJobList> {
  const result = await apiClient.GET("/training-jobs", {
    params: { query: { limit: 100, offset: 0 } },
  })
  return unwrap(result.data, result.response)
}

export async function downloadModelBundle(
  modelId: string,
  versionId: string
): Promise<{ blob: Blob; filename: string }> {
  const bundleUrl = new URL(
    `/api/models/${encodeURIComponent(modelId)}/versions/${encodeURIComponent(versionId)}/bundle`,
    window.location.origin
  )
  const response = await fetch(bundleUrl, { credentials: "same-origin" })
  if (!response.ok) {
    const payload = (await response
      .clone()
      .json()
      .catch(() => null)) as ErrorPayload | null
    if (response.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new Event("mccarthy:session-expired"))
    }
    throw new ApiError(
      response.status,
      payload?.error?.code ?? "model_bundle_download_failed",
      payload?.error?.message ?? "The model bundle could not be downloaded.",
      payload?.error?.request_id
    )
  }

  const disposition = response.headers.get("content-disposition") ?? ""
  const filenameMatch = disposition.match(
    /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i
  )
  const encodedFilename = filenameMatch?.[1] ?? filenameMatch?.[2]
  const filename = encodedFilename
    ? decodeURIComponent(encodedFilename.replace(/^"|"$/g, ""))
    : "model-bundle.zip"
  return { blob: await response.blob(), filename }
}

export function modelErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const messages: Record<string, string> = {
      training_run_not_succeeded:
        "Only successfully completed training runs can be registered.",
      training_artifact_invalid:
        "The saved artifact failed its integrity check. Choose another successful run.",
      storage_quota_exceeded:
        "Registering this version would exceed your storage quota.",
      model_name_conflict:
        "A model with this name already exists. Choose a different name.",
      training_run_already_registered:
        "This training run is already registered in this model.",
      model_bundle_invalid:
        "This model bundle could not be verified. Its stored artifact may be damaged or incompatible.",
      model_bundle_too_large:
        "This model is too large to export with the current storage limit.",
      storage_space_low:
        "There is not enough free storage space to prepare the model bundle.",
    }
    return messages[error.code] ?? error.message
  }
  return error instanceof Error
    ? error.message
    : "The model request could not be completed. Please try again."
}
