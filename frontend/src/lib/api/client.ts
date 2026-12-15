import createClient from "openapi-fetch"

import type { paths } from "@/lib/api/schema"

const API_BASE_URL = "/api"

export function createApiClient(baseUrl = API_BASE_URL) {
  return createClient<paths>({ baseUrl })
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
