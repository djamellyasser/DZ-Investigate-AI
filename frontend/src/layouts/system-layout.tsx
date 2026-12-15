import { ShieldCheck } from "lucide-react"
import type { ReactNode } from "react"

export function SystemLayout({ name, children }: { name: string; children: ReactNode }) {
  return (
    <>
      <header className="border-b border-border bg-background">
        <div className="mx-auto flex h-17 max-w-5xl items-center gap-3 px-5 sm:px-8">
          <span className="grid size-9 place-items-center rounded-lg bg-[#7F1D1D] text-white">
            <ShieldCheck aria-hidden="true" size={20} />
          </span>
          <span className="text-sm font-bold tracking-tight">{name}</span>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-5 py-10 sm:px-8 sm:py-15">{children}</main>
    </>
  )
}
