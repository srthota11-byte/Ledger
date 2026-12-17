import { act, cleanup, renderHook, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { api } from '../lib/api'
import type { TransactionPage } from '../types'
import { defaultQuery, useTransactions } from './useTransactions'

const initial: TransactionPage = { items: [], total: 34, page: 1, pages: 2, page_size: 25 }
afterEach(() => { cleanup(); vi.restoreAllMocks() })

describe('transaction query results', () => {
  it('keeps all applied fields on paging and refresh, then clamps an out-of-range page', async () => {
    const fetch = vi.spyOn(api, 'transactions').mockResolvedValue(initial)
    const { result } = renderHook(() => useTransactions(api.transactions, initial, ''))
    await waitFor(() => expect(result.current.pending).toBe(false))
    const query = { ...defaultQuery, search: 'Cafe', category: 'Other', needs_review: 'true', start_date: '2026-01-01', end_date: '2026-12-31', sort: 'amount_asc', page: 2 }
    fetch.mockResolvedValue({ ...initial, page: 2 })
    await act(() => result.current.load(query))
    expect(result.current.query).toEqual(query)
    expect(new URLSearchParams(fetch.mock.lastCall?.[0])).toEqual(new URLSearchParams({ search: 'Cafe', category: 'Other', needs_review: 'true', start_date: '2026-01-01', end_date: '2026-12-31', sort: 'amount_asc', page: '2' }))
    fetch.mockResolvedValueOnce({ ...initial, total: 25, page: 2, pages: 1 })
      .mockResolvedValueOnce({ ...initial, total: 25, page: 1, pages: 1 })
    await act(() => result.current.retry())
    expect(result.current.query).toEqual({ ...query, page: 1 })
    expect(result.current.data.total).toBe(25)
    expect(new URLSearchParams(fetch.mock.lastCall?.[0]).get('category')).toBe('Other')
  })

  it('retains successful results on failure and ignores a late older response', async () => {
    const fetch = vi.spyOn(api, 'transactions').mockResolvedValue(initial)
    const { result } = renderHook(() => useTransactions(api.transactions, initial, ''))
    await waitFor(() => expect(result.current.pending).toBe(false))
    let finishOld!: (value: TransactionPage) => void
    fetch.mockReturnValueOnce(new Promise(resolve => { finishOld = resolve }))
      .mockResolvedValueOnce({ ...initial, total: 1, pages: 1 })
    let old!: Promise<void>
    act(() => { old = result.current.load({ ...defaultQuery, search: 'old' }) })
    await act(() => result.current.load({ ...defaultQuery, search: 'new' }))
    await act(async () => { finishOld({ ...initial, total: 99 }); await old })
    expect(result.current.data.total).toBe(1)
    expect(result.current.query.search).toBe('new')
    fetch.mockRejectedValueOnce(new Error('API unavailable'))
    await act(() => result.current.load({ ...defaultQuery, search: 'retry me' }))
    expect(result.current.error).toBe('API unavailable')
    expect(result.current.data.total).toBe(1)
    fetch.mockResolvedValueOnce({ ...initial, total: 3, pages: 1 })
    await act(() => result.current.retry())
    expect(result.current.query.search).toBe('retry me')
    expect(result.current.data.total).toBe(3)
  })
})
