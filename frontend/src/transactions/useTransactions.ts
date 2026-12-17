import { useCallback, useEffect, useRef, useState } from 'react'

import type { TransactionPage } from '../types'

export type TransactionQuery = {
  search: string
  category: string
  needs_review: string
  start_date: string
  end_date: string
  sort: string
  page: number
}

export const defaultQuery: TransactionQuery = {
  search: '', category: '', needs_review: '', start_date: '', end_date: '', sort: 'date_desc', page: 1,
}

export type FetchTransactions = (query?: string) => Promise<TransactionPage>

export function useTransactions(fetchTransactions: FetchTransactions, initialPage: TransactionPage, initialCategory: string, initialFilters: Partial<TransactionQuery> = {}) {
  const { needs_review = '', start_date = '', end_date = '' } = initialFilters
  const initialQuery = { ...defaultQuery, category: initialCategory, needs_review, start_date, end_date }
  const [result, setResult] = useState({
    data: initialCategory || needs_review || start_date || end_date ? { ...initialPage, items: [], total: 0, page: 1, pages: 1 } : initialPage,
    query: initialQuery,
  })
  const [pending, setPending] = useState(true)
  const [error, setError] = useState('')
  const requested = useRef(initialQuery)
  const version = useRef(0)

  const load = useCallback(async (query: TransactionQuery) => {
    const requestVersion = ++version.current
    requested.current = query
    setPending(true); setError('')
    try {
      const fetchPage = (active: TransactionQuery) => fetchTransactions(new URLSearchParams(
        Object.entries(active).filter(([, value]) => value !== '').map(([key, value]) => [key, String(value)]),
      ).toString())
      let data = await fetchPage(query)
      if (requestVersion !== version.current) return
      let effectiveQuery = query
      if (data.page > data.pages) {
        effectiveQuery = { ...query, page: data.pages }
        data = await fetchPage(effectiveQuery)
      }
      if (requestVersion !== version.current) return
      requested.current = effectiveQuery
      setResult({ data, query: effectiveQuery })
    } catch (cause) {
      if (requestVersion === version.current) setError(cause instanceof Error ? cause.message : 'Could not load transactions. Try again.')
    } finally {
      if (requestVersion === version.current) setPending(false)
    }
  }, [fetchTransactions])

  useEffect(() => {
    const generation = version
    const task = window.setTimeout(() => void load({ ...defaultQuery, category: initialCategory, needs_review, start_date, end_date }), 0)
    return () => { window.clearTimeout(task); generation.current++ }
  }, [initialCategory, needs_review, start_date, end_date, load])

  return { ...result, pending, error, load, retry: () => load(requested.current) }
}
