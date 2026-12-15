import { useCallback, useEffect, useState } from 'react'
import { api } from './api'

export function useData<T>(path: string | null) {
  const [result, setResult] = useState<{ path: string; data?: T; error?: string }>()
  const [revision, setRevision] = useState(0)
  const reload = useCallback(() => setRevision(last => last + 1), [])
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    api<T>(path, undefined, controller.signal)
      .then(data => setResult({ path, data }))
      .catch((err: Error) => { if (!controller.signal.aborted) setResult({ path, error: err.message }) })
    return () => controller.abort()
  }, [path, revision])
  const selected = result?.path === path ? result : undefined
  return { data: selected?.data, error: selected?.error, loading: !!path && !selected, reload }
}

export function useDebounced(value: string, delay = 250) {
  const [stable, setStable] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setStable(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return stable
}
