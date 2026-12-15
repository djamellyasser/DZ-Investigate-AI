export type Scalar = string | number | boolean | null
export type Data = Scalar | Data[] | { [key: string]: Data }
export type Row = { [key: string]: Data }
export interface Page<T = Row> { items: T[]; total: number; page: number; limit: number }
export interface Session { username: string; role: 'analyst' | 'admin'; name: string }
export interface Fact {
  id: string; description: string; value: Data; provenance: Row | null
  references: { source_type: string; record_id: string; source_system: string }[]
  verification_arguments: Row; verification_event?: number | null
}
export interface EventEntry { seq: number; kind: string; payload: Row; created_at: string; case_id?: string }
export interface Draft {
  facts: Fact[]; alternatives_to_test: string[]; uncertainties: string[]; missing_information: string[]
}
export interface Revision {
  version: number; title: string; observations: string; author: string; created_at: string
  sections?: Record<string, string>
  review?: { disposition: string; reviewer: string; notes: string }
}
export interface Investigation {
  id: string; alert_id: string; analyst: string; cutoff: string; status: string; created_at: string; updated_at: string
  summary: { draft?: Draft; usage?: Record<string, number>; alert?: Row; round_number?: number }
  cancel_requested?: boolean; report?: Revision; events: EventEntry[]; evidence: { fact: Fact }[]
}
export interface ToolResult<T = Row> {
  data: T | null; status: string; limitations: string[]; error?: { message: string }
}
export const base = (import.meta.env?.VITE_API_BASE_URL || '').replace(/\/$/, '') + '/api/portal'
export const url = (path: string) => base + path
export class RequestError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}
export async function api<T>(path: string, body?: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url(path), {
    credentials: 'include', signal, cache: 'no-store',
    ...(body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  })
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401 && path !== '/login') window.dispatchEvent(new Event('dz:session-expired'))
    const message = data?.error?.message ?? data?.detail
    throw new RequestError(response.status, typeof message === 'string' ? message : 'The request could not be completed.')
  }
  return data as T
}

export function params(values: Record<string, string | number | undefined>) {
  const search = new URLSearchParams()
  Object.entries(values).forEach(([key, val]) => { if (val !== undefined && val !== '') search.set(key, String(val)) })
  const result = search.toString()
  return result ? `?${result}` : ''
}
export function rows(value: unknown): Row[] { return Array.isArray(value) ? value as Row[] : [] }
export function record(value: unknown): Row { return value && typeof value === 'object' && !Array.isArray(value) ? value as Row : {} }
export function str(value: unknown) { return value == null ? '' : String(value) }
export function label(value: string) { return value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase()) }
