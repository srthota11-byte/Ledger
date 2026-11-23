import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from './App'
import { api } from './lib/api'

const emptyDashboard = {
  income_cents: 0,
  expense_cents: 0,
  net_cash_flow_cents: 0,
  spending_by_category: [],
  monthly_spending: [],
  recent_transactions: [],
  largest_expenses: [],
}

function mockAppData() {
  vi.spyOn(api, 'dashboard').mockResolvedValue(emptyDashboard)
  vi.spyOn(api, 'transactions').mockResolvedValue({
    items: [], total: 0, page: 1, page_size: 25, pages: 1,
  })
  vi.spyOn(api, 'categories').mockResolvedValue(['Groceries', 'Other'])
  vi.spyOn(api, 'merchantRules').mockResolvedValue([])
  vi.spyOn(api, 'recurring').mockResolvedValue([])
  vi.spyOn(api, 'duplicates').mockResolvedValue([])
}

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
    mockAppData()
    vi.spyOn(api, 'loadDemo').mockResolvedValue({ created: 2, fictional: true })
    render(<App />)

    fireEvent.click(await screen.findByRole('button', { name: /explore demo/i }))

    expect(await screen.findByText('Fictional demo data loaded.')).toBeInTheDocument()
  })

  it('creates a category and manages a prospective merchant rule in Settings', async () => {
    mockAppData()
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    vi.spyOn(api, 'createCategory').mockResolvedValue({ name: 'Campus treats' })
    vi.spyOn(api, 'createMerchantRule').mockResolvedValue({
      id: 7, merchant: 'BLUE BOTTLE', category: 'Campus treats',
    })
    vi.spyOn(api, 'updateMerchantRule').mockResolvedValue({
      id: 7, merchant: 'BLUE BOTTLE', category: 'Groceries',
    })
    vi.spyOn(api, 'deleteMerchantRule').mockResolvedValue(undefined)
    render(<App />)

    fireEvent.click(await screen.findByRole('button', { name: 'Settings' }))
    fireEvent.change(screen.getByLabelText('New category name'), {
      target: { value: 'Campus treats' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Add category' }))

    const categorySelect = await screen.findByLabelText('Rule category')
    expect(within(categorySelect).getByRole('option', { name: 'Campus treats' })).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Merchant'), { target: { value: 'SQ *Blue Bottle' } })
    fireEvent.change(categorySelect, { target: { value: 'Campus treats' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add rule' }))

    const ruleRow = (await screen.findByText('BLUE BOTTLE')).closest('.rule-row') as HTMLElement
    expect(within(ruleRow).getByText('Campus treats')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Edit rule for BLUE BOTTLE' }))
    fireEvent.change(screen.getByLabelText('Rule category'), { target: { value: 'Groceries' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save rule' }))
    await waitFor(() => expect(within(ruleRow).getByText('Groceries')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: 'Delete rule for BLUE BOTTLE' }))
    await waitFor(() => expect(screen.queryByText('BLUE BOTTLE')).not.toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: 'Transactions' }))
    expect(within(screen.getByLabelText('Filter by category')).getByRole('option', {
      name: 'Campus treats',
    })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Add transaction' }))
    expect(within(screen.getByLabelText('Category')).getByRole('option', {
      name: 'Campus treats',
    })).toBeInTheDocument()
  })

  it('offers automatic categorization for new manual transactions', async () => {
    mockAppData()
    vi.spyOn(api, 'createTransaction').mockResolvedValue({
      id: 1,
      date: '2026-11-23',
      description: 'Blue Bottle',
      merchant_normalized: 'BLUE BOTTLE',
      amount_cents: -500,
      category: 'Groceries',
      kind: 'expense',
      account: null,
      notes: null,
      created_at: '2026-11-23T00:00:00',
    })
    render(<App />)

    fireEvent.click(await screen.findByRole('button', { name: 'Transactions' }))
    fireEvent.click(screen.getByRole('button', { name: 'Add transaction' }))

    expect(screen.getByLabelText('Category')).toHaveValue('')
    expect(within(screen.getByLabelText('Category')).getByRole('option', {
      name: 'Automatic — use merchant rules',
    })).toBeInTheDocument()
    expect(screen.getByLabelText('Type')).toHaveValue('')
  })
})
