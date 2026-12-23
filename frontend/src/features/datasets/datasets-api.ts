import { apiClient, getApiResponsePayload } from "@/lib/api/client"
import {
  ApiError,
  CsrfRetryRequiredError,
  ensureCsrfToken,
  refreshCsrfToken,
} from "@/features/auth/auth-api"
import { clearCsrfToken } from "@/lib/api/csrf-token"
import type { components } from "@/lib/api/schema"

export type DatasetSummary = components["schemas"]["DatasetSummaryResponse"]
export type DatasetDetail = components["schemas"]["DatasetDetailResponse"]
export type DatasetVersion = components["schemas"]["DatasetVersionResponse"]
export type DatasetLimits = components["schemas"]["DatasetLimitsResponse"]
export type DatasetUploadResponse =
  components["schemas"]["DatasetUploadResponse"]
export type DatasetPreview = components["schemas"]["DatasetPreviewResponse"]
export type ExperimentPreview =
  components["schemas"]["ExperimentPreviewResponse"]
export type ExperimentPreviewRequest =
  components["schemas"]["ExperimentPreviewRequest"]
export type DatasetDeletionImpact =
  components["schemas"]["DatasetDeletionImpactResponse"]
export type DatasetDeletionResponse =
  components["schemas"]["DatasetDeletionResponse"]

export type DatasetColumnProfile = {
  name: string
  type: string
  null_count: number
  distinct_count: number | null
  distinct_count_lower_bound: number
  examples: string[]
  minimum?: string | number
  maximum?: string | number
  top_values?: { value: string; count: number }[]
}

const API_BASE_URL =
  import.meta.env.MODE === "test" ? "http://localhost/api" : "/api"

type ErrorPayload = {
  error?: {
    code?: string
    message?: string
    request_id?: string
  }
  impact?: DatasetDeletionImpact
}

export class DatasetDeletionError extends ApiError {
  readonly impact?: DatasetDeletionImpact

  constructor(
    status: number,
    code: string,
    message: string,
    requestId?: string,
    impact?: DatasetDeletionImpact
  ) {
    super(status, code, message, requestId)
    this.name = "DatasetDeletionError"
    this.impact = impact
  }
}

function unwrap<T>(data: T | undefined, response: Response): T {
  if (!response.ok) {
    const error = getApiResponsePayload(response) as ErrorPayload | undefined
    throw new ApiError(
      response.status,
      error?.error?.code ?? "request_failed",
      error?.error?.message ??
        "The request could not be completed. Please try again.",
      error?.error?.request_id
    )
  }
  if (data === undefined) throw new Error("The API returned an empty response.")
  return data
}

export async function listDatasets(limit = 25, offset = 0) {
  const result = await apiClient.GET("/datasets", {
    params: { query: { limit, offset } },
  })
  return unwrap(result.data, result.response)
}

export async function getDataset(datasetId: string) {
  const result = await apiClient.GET("/datasets/{dataset_id}", {
    params: { path: { dataset_id: datasetId } },
  })
  return unwrap(result.data, result.response)
}

export async function getDatasetLimits() {
  const result = await apiClient.GET("/system/limits")
  return unwrap(result.data, result.response)
}
export async function getDatasetPreview(
  datasetId: string,
  versionId: string,
  limit = 20
) {
  const result = await apiClient.GET(
    "/datasets/{dataset_id}/versions/{version_id}/preview",
    {
      params: {
        path: { dataset_id: datasetId, version_id: versionId },
        query: { limit },
      },
    }
  )
  return unwrap(result.data, result.response)
}

export async function createExperimentPreview(
  datasetId: string,
  versionId: string,
  payload: ExperimentPreviewRequest
): Promise<ExperimentPreview> {
  const result = await apiClient.POST(
    "/datasets/{dataset_id}/versions/{version_id}/experiment-preview",
    {
      params: { path: { dataset_id: datasetId, version_id: versionId } },
      body: payload,
    }
  )
  return unwrap(result.data, result.response)
}

export async function getDatasetDeletionImpact(datasetId: string) {
  const result = await apiClient.GET("/datasets/{dataset_id}/deletion-impact", {
    params: { path: { dataset_id: datasetId } },
  })
  return unwrap(result.data, result.response)
}

export async function deleteDataset(
  datasetId: string,
  impactToken: string
): Promise<DatasetDeletionResponse> {
  const csrfToken = await ensureCsrfToken()
  const query = new URLSearchParams({
    cascade: "true",
    impact_token: impactToken,
  })
  const response = await fetch(
    `${API_BASE_URL}/datasets/${encodeURIComponent(datasetId)}?${query.toString()}`,
    {
      method: "DELETE",
      credentials: "same-origin",
      headers: { "X-CSRF-Token": csrfToken },
    }
  )

  const payload = (await response.json().catch(() => null)) as
    | (ErrorPayload & {
        dataset_id?: string
        status?: "deletion_queued"
        files_queued?: number
        total_bytes?: number
        message?: string
      })
    | null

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
    throw new DatasetDeletionError(
      response.status,
      error?.code ?? "request_failed",
      error?.message ?? "The dataset could not be deleted. Please try again.",
      error?.request_id,
      payload?.impact
    )
  }

  if (
    payload?.status !== "deletion_queued" ||
    typeof payload.dataset_id !== "string" ||
    typeof payload.files_queued !== "number" ||
    typeof payload.total_bytes !== "number" ||
    typeof payload.message !== "string"
  ) {
    throw new Error("The API returned an invalid dataset deletion response.")
  }
  return payload as DatasetDeletionResponse
}

export async function renameDataset(datasetId: string, name: string) {
  const result = await apiClient.PATCH("/datasets/{dataset_id}", {
    params: { path: { dataset_id: datasetId } },
    body: { name },
  })
  return unwrap(result.data, result.response)
}

async function uploadMultipart(
  path: string,
  formData: FormData
): Promise<DatasetUploadResponse> {
  const token = await ensureCsrfToken()
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "X-CSRF-Token": token },
    body: formData,
  })

  if (!response.ok) {
    const payload = (await response
      .clone()
      .json()
      .catch(() => null)) as ErrorPayload | null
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
    throw new ApiError(
      response.status,
      error?.code ?? "request_failed",
      error?.message ?? "The upload could not be completed. Please try again.",
      error?.request_id
    )
  }

  return (await response.json()) as DatasetUploadResponse
}

export async function createDataset(name: string, file: File) {
  const formData = new FormData()
  formData.set("name", name)
  formData.set("file", file)
  return uploadMultipart("/datasets", formData)
}

export async function uploadDatasetVersion(datasetId: string, file: File) {
  const formData = new FormData()
  formData.set("file", file)
  return uploadMultipart(
    `/datasets/${encodeURIComponent(datasetId)}/versions`,
    formData
  )
}

export function getProfileColumns(
  version: DatasetVersion
): DatasetColumnProfile[] {
  const columns = version.profile?.columns
  if (!Array.isArray(columns)) return []

  return columns.filter((column): column is DatasetColumnProfile => {
    if (!column || typeof column !== "object") return false
    const candidate = column as Record<string, unknown>
    return (
      typeof candidate.name === "string" &&
      typeof candidate.type === "string" &&
      typeof candidate.null_count === "number" &&
      typeof candidate.distinct_count_lower_bound === "number" &&
      Array.isArray(candidate.examples)
    )
  }) as DatasetColumnProfile[]
}

export function datasetErrorMessage(error: unknown): string {
  if (error instanceof CsrfRetryRequiredError) return error.message
  if (error instanceof ApiError) {
    const messages: Record<string, string> = {
      unsupported_file_type: "Choose a CSV, XLSX, or XLS file.",
      empty_file: "The selected file is empty.",
      file_too_large: "The file exceeds the upload limit for this workspace.",
      storage_quota_exceeded:
        "This upload would exceed your available storage.",
      queue_full: "Dataset processing is busy. Try again shortly.",
      storage_space_low: "Dataset storage is temporarily low on free space.",
      storage_unavailable: "Dataset storage is temporarily unavailable.",
      invalid_dataset_name: "Enter a valid dataset name.",
      upload_request_too_large: "The upload request exceeds the server limit.",
      deletion_impact_stale:
        "The dataset changed since the preview. Review the updated impact before confirming again.",
      dataset_delete_blocked:
        "Dataset processing is still active. Wait for it to finish before deleting.",
      cascade_confirmation_required:
        "Review the deletion impact and confirm the cascade before deleting.",
      too_many_categories:
        "A selected categorical feature exceeds the configured category limit. Exclude it or reduce its cardinality.",
      too_many_features:
        "The selected preprocessing options generate too many features. Reduce the selected columns or encoding width.",
      memory_estimate_exceeded:
        "The estimated training matrix exceeds the configured memory budget. Reduce the data or generated feature count.",
      preview_input_memory_exceeded:
        "The selected source columns are too large to prepare safely in the API memory budget. Select fewer columns or a smaller dataset.",
      stratification_not_possible:
        "The selected split cannot preserve all target classes. Adjust the split or turn stratification off.",
      invalid_ordinal_order:
        "The ordinal category order must include every observed category and be unique.",
      sparse_not_applicable:
        "Sparse output requires at least one one-hot encoded feature. Choose one-hot encoding or dense output.",
    }
    return messages[error.code] ?? error.message
  }
  return error instanceof Error
    ? error.message
    : "The request could not be completed."
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  const units = ["KB", "MB", "GB", "TB"]
  let value = bytes / 1024
  let unit = units[0]
  for (let index = 0; value >= 1024 && index < units.length - 1; index += 1) {
    value /= 1024
    unit = units[index + 1]
  }
  return `${new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 }).format(value)} ${unit}`
}

export function formatDate(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return "Unknown date"
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date)
}

export function formatCount(value: number | null): string {
  return value === null ? "—" : new Intl.NumberFormat().format(value)
}
