import { apiClient, getApiResponsePayload } from "@/lib/api/client"
import { ApiError } from "@/features/auth/auth-api"
import type { components } from "@/lib/api/schema"

export type Deployment = components["schemas"]["DeploymentResponse"]
export type DeploymentList = components["schemas"]["DeploymentListResponse"]
export type DeploymentAPIKey = components["schemas"]["DeploymentAPIKeyResponse"]
export type DeploymentAPIKeyList =
  components["schemas"]["DeploymentAPIKeyListResponse"]
export type DeploymentAPIKeySecret =
  components["schemas"]["DeploymentAPIKeyCreateResponse"]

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
        "The deployment request could not be completed. Please try again.",
      error?.error?.request_id
    )
  }
  if (data === undefined) throw new Error("The API returned an empty response.")
  return data
}

export async function listDeployments(
  limit = 100,
  offset = 0
): Promise<DeploymentList> {
  const result = await apiClient.GET("/deployments", {
    params: { query: { limit, offset } },
  })
  return unwrap(result.data, result.response)
}

export async function getDeployment(deploymentId: string): Promise<Deployment> {
  const result = await apiClient.GET("/deployments/{deployment_id}", {
    params: { path: { deployment_id: deploymentId } },
  })
  return unwrap(result.data, result.response)
}

export async function createDeployment(payload: {
  model_version_id: string
  name: string
}): Promise<Deployment> {
  const result = await apiClient.POST("/deployments", { body: payload })
  return unwrap(result.data, result.response)
}

export async function activateDeployment(
  deploymentId: string
): Promise<Deployment> {
  const result = await apiClient.POST("/deployments/{deployment_id}/activate", {
    params: { path: { deployment_id: deploymentId } },
  })
  return unwrap(result.data, result.response)
}

export async function deactivateDeployment(
  deploymentId: string
): Promise<Deployment> {
  const result = await apiClient.POST(
    "/deployments/{deployment_id}/deactivate",
    { params: { path: { deployment_id: deploymentId } } }
  )
  return unwrap(result.data, result.response)
}

export async function listDeploymentAPIKeys(
  deploymentId: string,
  limit = 100,
  offset = 0
): Promise<DeploymentAPIKeyList> {
  const result = await apiClient.GET("/deployments/{deployment_id}/api-keys", {
    params: { path: { deployment_id: deploymentId }, query: { limit, offset } },
  })
  return unwrap(result.data, result.response)
}

export async function createDeploymentAPIKey(
  deploymentId: string,
  label: string
): Promise<DeploymentAPIKeySecret> {
  const result = await apiClient.POST("/deployments/{deployment_id}/api-keys", {
    params: { path: { deployment_id: deploymentId } },
    body: { label },
  })
  return unwrap(result.data, result.response)
}

export async function revokeDeploymentAPIKey(
  deploymentId: string,
  apiKeyId: string
): Promise<DeploymentAPIKey> {
  const result = await apiClient.POST(
    "/deployments/{deployment_id}/api-keys/{api_key_id}/revoke",
    {
      params: { path: { deployment_id: deploymentId, api_key_id: apiKeyId } },
    }
  )
  return unwrap(result.data, result.response)
}

export async function rotateDeploymentAPIKey(
  deploymentId: string,
  apiKeyId: string
): Promise<DeploymentAPIKeySecret> {
  const result = await apiClient.POST(
    "/deployments/{deployment_id}/api-keys/{api_key_id}/rotate",
    {
      params: { path: { deployment_id: deploymentId, api_key_id: apiKeyId } },
    }
  )
  return unwrap(result.data, result.response)
}

export function deploymentErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const messages: Record<string, string> = {
      deployment_name_conflict:
        "A deployment with this name already exists. Choose another name.",
      api_key_limit_reached:
        "This deployment has reached its active API key limit. Revoke an unused key before creating or rotating another.",
      api_key_not_active:
        "Only an active API key can be rotated. Revoke or wait for the existing key to expire instead.",
      artifact_load_timeout:
        "The model artifact took too long to load. The deployment was not activated; retry shortly.",
      prediction_timeout:
        "The model self-check exceeded its time limit. The deployment was not activated.",
      inference_capacity_exceeded:
        "Inference capacity is busy. Wait briefly, then retry.",
      artifact_too_large_for_cache:
        "This model is larger than the configured inference cache budget and cannot be activated.",
      artifact_integrity_mismatch:
        "The stored model artifact no longer matches its registered integrity record.",
      artifact_metadata_mismatch:
        "The stored model metadata no longer matches its immutable registered snapshot.",
      artifact_metadata_invalid:
        "The model's saved input schema is incomplete or invalid.",
      artifact_invalid_structure:
        "The model uses an unsupported preprocessing pipeline and cannot be activated.",
    }
    return messages[error.code] ?? error.message
  }
  return error instanceof Error
    ? error.message
    : "The deployment request could not be completed. Please try again."
}
