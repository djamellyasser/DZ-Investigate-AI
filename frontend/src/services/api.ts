import type { Health, ProjectInfo, ServiceState } from "@/types/status"

const baseUrl = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "")

export class ServiceError extends Error {
  readonly status: ServiceState

  constructor(message: string, status: ServiceState = "unavailable") {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, method = "GET"): Promise<T> {
  const response = await fetch(`${baseUrl}/api${path}`, {
    method,
    cache: "no-store",
    signal: AbortSignal.timeout(method === "POST" ? 120_000 : 10_000),
  })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    const state = data?.status === "not_configured" || data?.status === "error" ? data.status : "unavailable"
    throw new ServiceError(
      typeof data?.message === "string" ? data.message : `Service returned HTTP ${response.status}.`, state,
    )
  }
  return response.json() as Promise<T>
}

export const api = {
  backend: () => request<Health>("/health"),
  database: () => request<Health>("/health/database"),
  info: () => request<ProjectInfo>("/info"),
  testLlm: () => request<Health>("/health/llm", "POST"),
}
