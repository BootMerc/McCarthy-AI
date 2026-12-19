import { apiClient, getApiResponsePayload } from "@/lib/api/client"
import {
  clearCsrfToken,
  getCsrfToken,
  setCsrfToken,
} from "@/lib/api/csrf-token"
import type { components } from "@/lib/api/schema"

export type AuthUser = components["schemas"]["UserResponse"]

type ErrorPayload = {
  error?: {
    code?: string
    message?: string
    request_id?: string
  }
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId?: string

  constructor(
    status: number,
    code: string,
    message: string,
    requestId?: string
  ) {
    super(message)
    this.status = status
    this.code = code
    this.requestId = requestId
    this.name = "ApiError"
  }
}

export class CsrfRetryRequiredError extends Error {
  constructor() {
    super("Your security token was refreshed. Submit the form again to retry.")
    this.name = "CsrfRetryRequiredError"
  }
}

let csrfBootstrap: Promise<string> | null = null

export async function ensureCsrfToken(): Promise<string> {
  const existing = getCsrfToken()
  if (existing) return existing

  if (!csrfBootstrap) {
    csrfBootstrap = (async () => {
      const result = await apiClient.GET("/auth/csrf")
      if (!result.response.ok) {
        throw await createApiError(result.response)
      }
      if (!result.data?.csrf_token) {
        throw new Error("The API did not return a CSRF token.")
      }
      setCsrfToken(result.data.csrf_token)
      return result.data.csrf_token
    })().finally(() => {
      csrfBootstrap = null
    })
  }

  return csrfBootstrap
}

export async function refreshCsrfToken(): Promise<string> {
  clearCsrfToken()
  csrfBootstrap = null
  return ensureCsrfToken()
}

async function createApiError(response: Response): Promise<ApiError> {
  const payload = getApiResponsePayload(response) as ErrorPayload | undefined
  const error = payload?.error

  return new ApiError(
    response.status,
    error?.code ?? "request_failed",
    error?.message ?? "The request could not be completed. Please try again.",
    error?.request_id
  )
}

async function unwrap<T>(data: T | undefined, response: Response): Promise<T> {
  if (!response.ok) {
    const error = await createApiError(response)
    if (error.status === 403 && error.code === "csrf_invalid") {
      await refreshCsrfToken()
      throw new CsrfRetryRequiredError()
    }
    throw error
  }
  if (data === undefined) {
    throw new Error("The API returned an empty response.")
  }
  return data
}

export async function getCurrentUser(): Promise<AuthUser | null> {
  await ensureCsrfToken()
  const result = await apiClient.GET("/auth/me")
  if (result.response.status === 401) return null
  return unwrap(result.data, result.response)
}

export async function registerAccount(payload: {
  email: string
  display_name: string
  password: string
}) {
  await ensureCsrfToken()
  const result = await apiClient.POST("/auth/register", { body: payload })
  return unwrap(result.data, result.response)
}

export async function loginAccount(payload: {
  email: string
  password: string
  remember_me: boolean
}): Promise<AuthUser> {
  await ensureCsrfToken()
  const result = await apiClient.POST("/auth/login", { body: payload })
  const user = await unwrap(result.data, result.response)
  // Login rotates the anonymous session cookie. The old CSRF token is no longer valid.
  clearCsrfToken()
  await ensureCsrfToken()
  return user
}

export async function updateDisplayName(
  display_name: string
): Promise<AuthUser> {
  await ensureCsrfToken()
  const result = await apiClient.PATCH("/auth/profile", {
    body: { display_name },
  })
  return unwrap(result.data, result.response)
}

export async function changeAccountPassword(payload: {
  current_password: string
  new_password: string
}) {
  await ensureCsrfToken()
  const result = await apiClient.PATCH("/auth/password", { body: payload })
  const response = await unwrap(result.data, result.response)
  clearCsrfToken()
  return response
}

export async function logoutCurrentSession() {
  await ensureCsrfToken()
  const result = await apiClient.POST("/auth/logout")
  const response = await unwrap(result.data, result.response)
  clearCsrfToken()
  return response
}

export async function logoutEverywhere() {
  await ensureCsrfToken()
  const result = await apiClient.POST("/auth/logout-all")
  const response = await unwrap(result.data, result.response)
  clearCsrfToken()
  return response
}
