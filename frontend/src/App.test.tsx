import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from './App'
import { api } from './lib/api'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('Ledger shell', () => {
  it('offers the primary financial workflows in accessible navigation', () => {
    render(<App />)

    expect(screen.getByRole('navigation', { name: /primary/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /overview/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /transactions/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /recurring/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /alerts/i })).toBeInTheDocument()
  })

  it('keeps a success notice visible after refreshing imported data', async () => {
    vi.spyOn(api, 'dashboard').mockResolvedValue({
      income_cents: 0,
      expense_cents: 0,
      net_cash_flow_cents: 0,
      spending_by_category: [],
      monthly_spending: [],
      recent_transactions: [],
      largest_expenses: [],
    })
    vi.spyOn(api, 'transactions').mockResolvedValue({
      items: [], total: 0, page: 1, page_size: 25, pages: 1,
    })
    vi.spyOn(api, 'categories').mockResolvedValue([])
    vi.spyOn(api, 'recurring').mockResolvedValue([])
    vi.spyOn(api, 'duplicates').mockResolvedValue([])
    vi.spyOn(api, 'loadDemo').mockResolvedValue({ created: 2, fictional: true })
    render(<App />)

    fireEvent.click(await screen.findByRole('button', { name: /explore demo/i }))

    expect(await screen.findByText('Fictional demo data loaded.')).toBeInTheDocument()
  })
})
