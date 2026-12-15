import { CircleAlert, CircleCheck, CircleHelp, LoaderCircle, type LucideIcon } from "lucide-react"
import type { ReactNode } from "react"

import type { ServiceState } from "@/types/status"

const labels: Record<ServiceState, string> = {
  checking: "Checking",
  operational: "Operational",
  unavailable: "Unavailable",
  not_configured: "Not configured",
  configured: "Configured · Not tested",
  error: "Error",
  unknown: "Unknown",
}

export function ServiceStatus({ name, icon: Icon, description, state, children }: {
  name: string; icon: LucideIcon; description: string; state: ServiceState; children?: ReactNode
}) {
  const StatusIcon = state === "checking" ? LoaderCircle
    : state === "operational" ? CircleCheck
    : state === "unavailable" || state === "not_configured" || state === "error" ? CircleAlert : CircleHelp

  const tone = state === "operational" ? "bg-emerald-50 text-emerald-800"
    : state === "unavailable" || state === "not_configured" || state === "error" ? "bg-amber-50 text-amber-900"
    : "bg-slate-100 text-slate-700"

  return (
    <article className="flex flex-col items-start gap-3 rounded-xl border border-border bg-background p-5">
      <div className="grid size-10 place-items-center rounded-lg bg-red-50 text-[#7F1D1D]">
        <Icon size={20} aria-hidden="true" />
      </div>
      <h2 className="text-base font-semibold">{name}</h2>
      <p className="text-sm text-slate-600">{description}</p>
      <div className="mt-auto flex flex-wrap items-center gap-2 pt-2" aria-live="polite">
        <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}>
          <StatusIcon size={14} aria-hidden="true" /> {labels[state]}
        </span>
      </div>
      {children}
    </article>
  )
}
