import { useCallback, useRef, useState } from 'react'

import type { Dashboard } from '../types'

export type DashboardRange = { start_date: string; end_date: string }
export const allTime: DashboardRange = { start_date: '', end_date: '' }

export function useDashboard(fetchDashboard: (query?: string) => Promise<Dashboard>) {
  const [snapshot, setSnapshot] = useState<{ data: Dashboard | null; range: DashboardRange }>({ data: null, range: allTime })
  const [draft, setDraft] = useState(allTime)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [validation, setValidation] = useState('')
  const applied = useRef(allTime)
  const requested = useRef(allTime)
  const version = useRef(0)

  const load = useCallback(async (range: DashboardRange) => {
    const generation = ++version.current
    requested.current = range
    setPending(true); setError('')
    try {
      const query = new URLSearchParams(Object.entries(range).filter(([, value]) => value !== '')).toString()
      const data = await fetchDashboard(query)
      if (generation !== version.current) return
      applied.current = range
      setSnapshot({ data, range })
    } catch (cause) {
      if (generation === version.current) setError(cause instanceof Error ? cause.message : 'Could not load the dashboard. Try again.')
    } finally {
      if (generation === version.current) setPending(false)
    }
  }, [fetchDashboard])

  const apply = () => {
    if (draft.start_date && draft.end_date && draft.start_date > draft.end_date) {
      setValidation('Start date must be on or before end date. Change either date and apply again.')
      return
    }
    setValidation(''); void load(draft)
  }
  const clear = () => { setDraft(allTime); setValidation(''); void load(allTime) }
  const refreshApplied = useCallback(() => load(applied.current), [load])
  return { ...snapshot, draft, setDraft, pending, error, validation, apply, clear,
    refreshApplied, retry: () => load(requested.current) }
}
