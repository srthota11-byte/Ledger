import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { api } from '../lib/api'
import type { Dashboard } from '../types'
import { useDashboard } from './useDashboard'

const data: Dashboard = { income_cents: 150000, expense_cents: 18000, net_cash_flow_cents: 132000, spending_by_category: [], monthly_spending: [], recent_transactions: [], largest_expenses: [] }
afterEach(() => { cleanup(); vi.restoreAllMocks() })

it('refreshes the applied range and retains its successful data after failure', async () => {
  const fetch = vi.spyOn(api, 'dashboard').mockResolvedValue(data)
  const { result } = renderHook(() => useDashboard(api.dashboard))
  await act(() => result.current.refreshApplied())
  act(() => result.current.setDraft({ start_date: '2026-11-01', end_date: '2026-11-30' }))
  await act(async () => result.current.apply())
  expect(fetch).toHaveBeenLastCalledWith('start_date=2026-11-01&end_date=2026-11-30')
  await act(() => result.current.refreshApplied())
  expect(fetch).toHaveBeenLastCalledWith('start_date=2026-11-01&end_date=2026-11-30')
  act(() => result.current.setDraft({ start_date: '2027-01-01', end_date: '' }))
  fetch.mockRejectedValueOnce(new Error('API unavailable'))
  await act(async () => result.current.apply())
  expect(result.current.range.start_date).toBe('2026-11-01')
  expect(result.current.data).toEqual(data)
  expect(result.current.error).toBe('API unavailable')
  await act(() => result.current.retry())
  expect(result.current.range.start_date).toBe('2027-01-01')
  await act(async () => result.current.clear())
  expect(result.current.range).toEqual({ start_date: '', end_date: '' })
})

it('ignores an older response after a newer range or mutation refresh', async () => {
  let finish!: (value: Dashboard) => void
  vi.spyOn(api, 'dashboard').mockResolvedValueOnce(data)
    .mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
    .mockResolvedValueOnce({ ...data, income_cents: 42 })
  const { result } = renderHook(() => useDashboard(api.dashboard))
  await act(() => result.current.refreshApplied())
  act(() => result.current.setDraft({ start_date: '2027-01-01', end_date: '' }))
  act(() => result.current.apply())
  await act(() => result.current.refreshApplied())
  await act(async () => finish(data))
  expect(result.current.data?.income_cents).toBe(42)
  expect(result.current.range.start_date).toBe('')
})
