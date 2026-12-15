import { Cpu, Database, RefreshCw, Server } from "lucide-react"

import { ServiceStatus } from "@/components/service-status"
import { Button } from "@/components/ui/button"
import { useSystemStatus } from "@/hooks/use-system-status"
import { SystemLayout } from "@/layouts/system-layout"

export function SystemStatusPage() {
  const { info, backend, backendMessage, database, databaseMessage, llm, llmMessage, refreshing, refresh, testLlm } = useSystemStatus()
  const llmConfigured = info?.llm.configured === true

  return (
    <SystemLayout name={info?.name ?? "DZ-Investigate AI"}>
      <div className="mb-8 flex flex-wrap items-end justify-between gap-5">
        <div>
          <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">System status</h1>
          <p className="mt-3 max-w-lg text-sm leading-6 text-slate-600">
            {info?.description ?? "An investigation copilot for banking analysts reviewing fraud and AML/CFT alerts."}
          </p>
        </div>
        <Button variant="outline" disabled={refreshing || llm === "checking"} onClick={() => void refresh()}>
          <RefreshCw aria-hidden="true" /> {refreshing ? "Refreshing…" : "Refresh statuses"}
        </Button>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <ServiceStatus name="Backend API" icon={Server} state={backend} description={backendMessage || "FastAPI availability"} />
        <ServiceStatus name="PostgreSQL" icon={Database} state={database} description={databaseMessage || "Database query connectivity"} />
        <ServiceStatus name="LLM provider" icon={Cpu} state={llm}
          description={info ? `${info.llm.provider === "groq" ? "Groq" : info.llm.provider} · ${info.llm.model}` : "Provider configuration unavailable"}>
          {llmMessage && <p className="text-sm text-amber-900" role="alert">{llmMessage}</p>}
          <Button disabled={!llmConfigured || llm === "checking" || refreshing} onClick={() => void testLlm()}>
            {!refreshing && llm === "checking" ? "Testing…" : "Test LLM connection"}
          </Button>
        </ServiceStatus>
      </div>

      <footer className="mt-8 border-t border-border pt-5 text-sm text-slate-600">
        Application version <span className="font-medium text-foreground">{info?.version ?? "Unavailable"}</span>
      </footer>
    </SystemLayout>
  )
}
