import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { TransactionsPage } from '../App'
import { api } from '../lib/api'
import type { Transaction, TransactionPage } from '../types'

const transaction: Transaction = { id: 1, date: '2026-11-25', description: 'Audit Cafe', merchant_normalized: 'AUDIT CAFE', amount_cents: -500, category: 'Other', kind: 'expense', account: null, notes: null, created_at: '2026-11-25T00:00:00' }
const page: TransactionPage = { items: [transaction], total: 26, pages: 2, page: 1, page_size: 25 }
afterEach(() => { cleanup(); vi.restoreAllMocks() })

it('enters the transaction editor and returns focus to Add on Escape', async () => {
  vi.spyOn(api, 'transactions').mockResolvedValue(page)
  render(<TransactionsPage page={page} categories={['Other']} onRefresh={vi.fn().mockResolvedValue(undefined)}/>)
  const add = screen.getByRole('button', { name: 'Add transaction' })
  add.focus(); fireEvent.click(add)
  expect(screen.getByRole('button', { name: 'Close' })).toHaveFocus()
  fireEvent.keyDown(document.activeElement!, { key: 'Escape' })
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(add).toHaveFocus()
})

it('pages an applied query, resets filters and sort to page one, and retains the query after editing', async () => {
  const fetch = vi.spyOn(api, 'transactions').mockImplementation(async raw => {
    const query = new URLSearchParams(raw)
    return { ...page, page: Number(query.get('page') ?? 1) }
  })
  vi.spyOn(api, 'updateTransaction').mockResolvedValue({ ...transaction, category: 'Groceries' })
  const refreshed = vi.fn().mockResolvedValue(undefined)
  render(<TransactionsPage page={page} categories={['Other', 'Groceries']} onRefresh={refreshed}/>)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Next page' })).toBeEnabled())
  fireEvent.change(screen.getByLabelText('Search transactions'), { target: { value: 'Cafe' } })
  fireEvent.change(screen.getByLabelText('Filter by category'), { target: { value: 'Other' } })
  fireEvent.change(screen.getByLabelText('Start date'), { target: { value: '2026-01-01' } })
  fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))
  await waitFor(() => expect(screen.getByRole('button', { name: 'Next page' })).toBeEnabled())
  fireEvent.click(screen.getByRole('button', { name: 'Next page' }))
  await screen.findByText('Page 2 of 2 · 26 matching records')
  expect(new URLSearchParams(fetch.mock.lastCall?.[0]).get('search')).toBe('Cafe')
  expect(screen.getByRole('button', { name: 'Next page' })).toBeDisabled()
  fireEvent.change(screen.getByLabelText('Sort transactions'), { target: { value: 'amount_desc' } })
  await screen.findByText('Page 1 of 2 · 26 matching records')
  fireEvent.click(screen.getByRole('button', { name: 'Edit Audit Cafe' }))
  const editor = screen.getByRole('dialog', { name: 'Edit transaction' })
  fireEvent.change(within(editor).getByLabelText('Category'), { target: { value: 'Groceries' } })
  fireEvent.click(within(editor).getByRole('button', { name: 'Save transaction' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(new URLSearchParams(fetch.mock.lastCall?.[0]).get('category')).toBe('Other')
  expect(new URLSearchParams(fetch.mock.lastCall?.[0]).get('sort')).toBe('amount_desc')
  expect(refreshed).toHaveBeenCalledOnce()
  fireEvent.click(screen.getByRole('button', { name: 'Next page' }))
  await screen.findByText('Page 2 of 2 · 26 matching records')
  fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))
  await screen.findByText('Page 1 of 2 · 26 matching records')
  fireEvent.change(screen.getByLabelText('End date'), { target: { value: '2025-01-01' } })
  fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Start date must be on or before end date')
  fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  await waitFor(() => expect(screen.getByRole('button', { name: 'Next page' })).toBeEnabled())
  expect(new URLSearchParams(fetch.mock.lastCall?.[0]).get('search')).toBeNull()
})
