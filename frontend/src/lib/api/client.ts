import createClient from "openapi-fetch"

import type { paths } from "@/lib/api/schema"
import { clearCsrfToken, getCsrfToken } from "@/lib/api/csrf-token"

const API_BASE_URL =
  import.meta.env.MODE === "test"
    ? "http://localhost/api"
    : typeof window === "undefined"
      ? "/api"
      : new URL("/api", window.location.origin).toString()
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"])

type ErrorEnvelope = {
  error?: {
    code?: string
    message?: string
    request_id?: string
  }
}

const responsePayloads = new WeakMap<Response, ErrorEnvelope>()

export function getApiResponsePayload(response: Response) {
  return responsePayloads.get(response)
}

export function createApiClient(baseUrl = API_BASE_URL) {
  // Resolve fetch at request time so test/runtime interceptors installed after
  // module initialization are respected.
  const client = createClient<paths>({
    baseUrl,
    fetch: (request) => globalThis.fetch(request),
  })

  client.use({
    onRequest({ request }) {
      const headers = new Headers(request.headers)
      const token = getCsrfToken()

      if (UNSAFE_METHODS.has(request.method.toUpperCase()) && token) {
        headers.set("X-CSRF-Token", token)
      }

      return new Request(request, {
        credentials: "same-origin",
        headers,
      })
    },
    async onResponse({ request, response }) {
      if (!response.ok) {
        const payload = (await response
          .clone()
          .json()
          .catch(() => null)) as ErrorEnvelope | null
        if (payload) responsePayloads.set(response, payload)
      }

      if (response.status === 401) {
        clearCsrfToken()
        const path = new URL(request.url).pathname
        const publicOrBootstrapPath =
          path.endsWith("/auth/me") ||
          path.endsWith("/auth/login") ||
          path.endsWith("/auth/register") ||
          path.endsWith("/auth/csrf") ||
          path.startsWith("/health/")

        if (!publicOrBootstrapPath && typeof window !== "undefined") {
          window.dispatchEvent(new Event("mccarthy:session-expired"))
        }
      }

      if (response.status === 403) {
        const payload = getApiResponsePayload(response)
        if (payload?.error?.code === "csrf_invalid") {
          clearCsrfToken()
        }
      }

      return response
    },
  })

  return client
}

export const apiClient = createApiClient()

export type ApiClient = ReturnType<typeof createApiClient>

export async function getReadiness(client: ApiClient = apiClient) {
  const { data } = await client.GET("/health/ready")

  if (!data) {
    throw new Error("API readiness check returned no data")
  }

  return data
}
