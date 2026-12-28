import { apiClient, getApiResponsePayload } from "@/lib/api/client"
import { ApiError } from "@/features/auth/auth-api"
import type { components } from "@/lib/api/schema"

export type TrainingAlgorithm =
  components["schemas"]["TrainingAlgorithmResponse"]
export type TrainingAlgorithmParameter =
  components["schemas"]["TrainingAlgorithmParameterResponse"]
export type TrainingJobSubmission =
  components["schemas"]["TrainingJobSubmissionRequest"]
export type TrainingJobReceipt = components["schemas"]["TrainingJobResponse"]
export type TrainingJobDetail =
  components["schemas"]["TrainingJobDetailResponse"]
export type TrainingJobList = components["schemas"]["TrainingJobListResponse"]
export type TrainingJobLog = components["schemas"]["TrainingJobLogItem"]
export type TrainingJobLogs = components["schemas"]["TrainingJobLogsResponse"]
export type ExperimentComparison =
  components["schemas"]["ExperimentComparisonResponse"]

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
      error?.error?.message ??
        "The training request could not be completed. Please try again.",
      error?.error?.request_id
    )
  }
  if (data === undefined) throw new Error("The API returned an empty response.")
  return data
}

export async function getTrainingAlgorithmCatalog() {
  const result = await apiClient.GET("/training-jobs/algorithms")
  return unwrap(result.data, result.response)
}

export async function listTrainingJobs(limit = 25, offset = 0) {
  const result = await apiClient.GET("/training-jobs", {
    params: { query: { limit, offset } },
  })
  return unwrap(result.data, result.response)
}

export async function compareTrainingJobs(
  jobIds: string[]
): Promise<ExperimentComparison> {
  const result = await apiClient.POST("/training-jobs/compare", {
    body: { job_ids: jobIds },
  })
  return unwrap(result.data, result.response)
}

export function comparisonErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "comparison_context_mismatch") {
      return `${error.message} Select runs from the same dataset version with the same target and split settings.`
    }
    if (error.code === "comparison_runs_incomplete") {
      return "Only successfully completed runs can be compared. Remove any run that has not completed successfully."
    }
    if (error.code === "comparison_result_unavailable") {
      return "At least one selected run is missing complete evaluation metrics. Choose runs with saved test results."
    }
    return error.message
  }
  return error instanceof Error
    ? error.message
    : "The selected runs could not be compared. Please try again."
}

export async function createTrainingJob(
  datasetId: string,
  versionId: string,
  payload: TrainingJobSubmission
): Promise<TrainingJobReceipt> {
  const result = await apiClient.POST(
    "/datasets/{dataset_id}/versions/{version_id}/training-jobs",
    {
      params: { path: { dataset_id: datasetId, version_id: versionId } },
      body: payload,
    }
  )
  return unwrap(result.data, result.response)
}

export async function getTrainingJob(jobId: string) {
  const result = await apiClient.GET("/training-jobs/{job_id}", {
    params: { path: { job_id: jobId } },
  })
  return unwrap(result.data, result.response)
}

export async function getTrainingJobLogs(
  jobId: string,
  after = 0,
  limit = 100
) {
  const result = await apiClient.GET("/training-jobs/{job_id}/logs", {
    params: { path: { job_id: jobId }, query: { after, limit } },
  })
  return unwrap(result.data, result.response)
}

export async function cancelTrainingJob(jobId: string) {
  const result = await apiClient.POST("/training-jobs/{job_id}/cancel", {
    params: { path: { job_id: jobId } },
  })
  return unwrap(result.data, result.response)
}

export function trainingErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const messages: Record<string, string> = {
      queue_full:
        "The training queue is currently full. Wait for a run to finish and try again.",
      memory_estimate_exceeded:
        "This configuration exceeds the available training memory. Reduce the dataset or generated features.",
      algorithm_unavailable:
        "This estimator is not installed in the current environment.",
      task_type_mismatch:
        "Choose an estimator that matches the selected prediction task.",
      incompatible_matrix_format:
        "This estimator configuration is incompatible with the selected matrix format.",
      unknown_parameter:
        "One or more estimator options are no longer supported. Refresh the catalog and try again.",
      invalid_parameter:
        "One or more estimator options are outside the supported range.",
    }
    return messages[error.code] ?? error.message
  }
  return error instanceof Error
    ? error.message
    : "The training request could not be completed."
}
