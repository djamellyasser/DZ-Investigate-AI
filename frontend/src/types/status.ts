export interface ProjectInfo {
  name: string
  version: string
  description: string
  phase: 0
  llm: { provider: string; model: string; configured: boolean; status: "configured" | "not_configured" }
}

export interface Health {
  status: "operational"
}

export type ServiceState = "checking" | "operational" | "unavailable" | "configured" | "not_configured" | "error" | "unknown"
