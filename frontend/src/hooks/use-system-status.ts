import { useCallback, useEffect, useState } from "react"

import { api, ServiceError } from "@/services/api"
import type { ProjectInfo, ServiceState } from "@/types/status"

function diagnostic(reason: unknown, fallback: string) {
  return reason instanceof ServiceError ? reason.message : fallback
}

function readStatuses() {
  return Promise.allSettled([api.backend(), api.database(), api.info()] as const)
}

export function useSystemStatus() {
  const [info, setInfo] = useState<ProjectInfo | null>(null)
  const [backend, setBackend] = useState<ServiceState>("checking")
  const [database, setDatabase] = useState<ServiceState>("checking")
  const [llm, setLlm] = useState<ServiceState>("checking")
  const [llmMessage, setLlmMessage] = useState("")
  const [backendMessage, setBackendMessage] = useState("")
  const [databaseMessage, setDatabaseMessage] = useState("")
  const [refreshing, setRefreshing] = useState(true)

  const applyStatuses = useCallback(([health, db, metadata]: Awaited<ReturnType<typeof readStatuses>>) => {
    setBackend(health.status === "fulfilled" ? "operational" : "unavailable")
    setDatabase(db.status === "fulfilled" ? "operational" : "unavailable")
    setBackendMessage(health.status === "rejected" ? diagnostic(health.reason, "The browser could not reach FastAPI. Check the API URL and allowed origin.") : "")
    setDatabaseMessage(db.status === "rejected" ? diagnostic(db.reason, "The browser could not retrieve the database check from FastAPI.") : "")
    if (metadata.status === "fulfilled") {
      setInfo(metadata.value)
      setLlm(metadata.value.llm.status ?? (metadata.value.llm.configured ? "configured" : "not_configured"))
      if (!metadata.value.llm.configured) setLlmMessage("Set GROQ_API_KEY in the private root .env and restart the backend.")
    } else {
      setInfo(null)
      setLlm("unknown")
      setLlmMessage("Provider settings could not be retrieved from FastAPI.")
    }
    setRefreshing(false)
  }, [])

  useEffect(() => {
    let active = true
    void readStatuses().then((statuses) => {
      if (active) applyStatuses(statuses)
    })
    return () => { active = false }
  }, [applyStatuses])

  function refresh() {
    setRefreshing(true)
    setBackend("checking")
    setDatabase("checking")
    setLlm("checking")
    setLlmMessage("")
    void readStatuses().then(applyStatuses)
  }

  async function testLlm() {
    setLlm("checking")
    setLlmMessage("")
    try {
      await api.testLlm()
      setLlm("operational")
    } catch (error) {
      setLlm(error instanceof ServiceError ? error.status : "unavailable")
      setLlmMessage(diagnostic(error, "The browser could not complete the provider check."))
    }
  }

  return { info, backend, backendMessage, database, databaseMessage, llm, llmMessage, refreshing, refresh, testLlm }
}
