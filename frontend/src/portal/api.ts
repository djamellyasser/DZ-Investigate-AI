import { API_ROOT } from '../config/api'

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
  facts: Fact[]; analysis?: Row; alternatives_to_test: string[]; uncertainties: string[]; missing_information: string[]
}
export interface Revision {
  version: number; title: string; observations: string; author: string; created_at: string
  language?: 'en' | 'fr'
  analysis?: Row | null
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
export const base = API_ROOT + '/portal'
export const url = (path: string) => base + path
export class RequestError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}
export async function api<T>(path: string, body?: object, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(url(path), {
      credentials: 'include', signal, cache: 'no-store',
      ...(body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new RequestError(0, 'Unable to reach the DZ-Investigate API. Check that the backend is running at the configured API address.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401 && path !== '/login') window.dispatchEvent(new Event('dz:session-expired'))
    const message = data?.error?.message ?? data?.detail
    const safeMessage = response.status >= 500
      ? 'The server could not complete the request. Check the backend logs and database connection.'
      : typeof message === 'string' ? message : `The request failed with HTTP ${response.status}.`
    throw new RequestError(response.status, safeMessage)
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
