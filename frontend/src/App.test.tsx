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
  it.each(['needs_review', 'expense'] as const)('reviews %s credits in the displayed range, preserves unrelated edits, and refreshes classified totals', async kind => {
    mockAppData()
    const credit = { id: 1, date: '2026-11-25', description: 'Fictional Pay', merchant_normalized: 'FICTIONAL PAY', amount_cents: 120000, category: 'Other', kind, needs_review: true, account: null, notes: null, created_at: '2026-11-25T00:00:00' }
    let classified = false
    vi.mocked(api.dashboard).mockImplementation(async () => ({
      ...emptyDashboard, income_cents: classified ? 120000 : 0,
      unresolved_credit_count: classified ? 0 : 1, unresolved_credit_cents: classified ? 0 : 120000,
      recent_transactions: [credit],
    }))
    vi.mocked(api.transactions).mockImplementation(async query => ({
      items: query?.includes('needs_review=true') && classified ? [] : [credit],
      total: query?.includes('needs_review=true') && classified ? 0 : 1,
      page: 1, page_size: 25, pages: 1,
    }))
    vi.spyOn(api, 'updateTransaction').mockImplementation(async (_id, payload) => {
      if (payload.kind === 'income') classified = true
      return credit
    })
    render(<App />)
    expect(await screen.findByRole('region', { name: 'Credits needing review' })).toHaveTextContent('$1,200.00')
    fireEvent.change(screen.getByLabelText('Start date'), { target: { value: '2026-11-01' } })
    fireEvent.change(screen.getByLabelText('End date'), { target: { value: '2026-11-30' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply range' }))
    await waitFor(() => expect(screen.getByLabelText('Displayed dashboard range')).toHaveTextContent('2026-11-30'))
    fireEvent.change(screen.getByLabelText('Start date'), { target: { value: '2027-01-01' } })
    fireEvent.click(screen.getByRole('button', { name: 'Review credits' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Edit Fictional Pay' })).toBeEnabled())
    expect(screen.getByLabelText('Credit review')).toHaveValue('true')
    expect(screen.getByLabelText('Applied transaction filters')).toHaveTextContent('2026-11-01 through 2026-11-30')
    const query = new URLSearchParams(vi.mocked(api.transactions).mock.lastCall?.[0])
    expect(query.get('needs_review')).toBe('true')
    expect(query.get('start_date')).toBe('2026-11-01')
    expect(query.get('end_date')).toBe('2026-11-30')
    expect(query.get('page')).toBe('1')
    expect(screen.getByText('Needs review')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Edit Fictional Pay' }))
    fireEvent.change(screen.getByLabelText('Notes'), { target: { value: 'Verify source' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save transaction' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(vi.mocked(api.updateTransaction).mock.lastCall?.[1]).not.toHaveProperty('kind')
    expect(vi.mocked(api.updateTransaction).mock.lastCall?.[1].amount_cents).toBe(120000)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Edit Fictional Pay' })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: 'Edit Fictional Pay' }))
    fireEvent.change(screen.getByLabelText('Type'), { target: { value: 'income' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save transaction' }))
    expect(await screen.findByText('No matching transactions')).toBeInTheDocument()
    expect(screen.getByLabelText('Credit review')).toHaveValue('true')
    await waitFor(() => expect(api.dashboard).toHaveBeenLastCalledWith('start_date=2026-11-01&end_date=2026-11-30'))
    fireEvent.click(screen.getByRole('button', { name: 'Overview' }))
    expect(screen.queryByRole('region', { name: 'Credits needing review' })).not.toBeInTheDocument()
    expect(screen.getByText('Income').closest('article')).toHaveTextContent('$1,200.00')
  })
  it('names the import action and moves keyboard focus into and out of navigation', () => {
    render(<App />)
    expect(screen.getByRole('button', { name: 'Import CSV' })).toHaveAttribute('aria-label', 'Import CSV')
    const trigger = screen.getByRole('button', { name: 'Open menu' })
    trigger.focus(); fireEvent.click(trigger)
    expect(screen.getByRole('button', { name: 'Close menu' })).toHaveFocus()
    fireEvent.keyDown(document.activeElement!, { key: 'Escape' })
    expect(screen.queryByRole('dialog', { name: 'Navigation menu' })).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
  })
  it('shares dashboard range across screens, keeps it after an edit, and clears filtered emptiness', async () => {
    mockAppData()
    const expense = { id: 1, date: '2026-11-01', description: 'Boundary expense', merchant_normalized: 'BOUNDARY EXPENSE', amount_cents: -10000, category: 'Other', kind: 'expense' as const, account: null, notes: null, created_at: '2026-11-01T00:00:00' }
    const populated = { ...emptyDashboard, income_cents: 150000, expense_cents: 18000, net_cash_flow_cents: 132000, recent_transactions: [expense], largest_expenses: [expense] }
    vi.mocked(api.transactions).mockResolvedValue({ items: [expense], total: 1, page: 1, page_size: 25, pages: 1 })
    vi.mocked(api.dashboard).mockImplementation(async query => query?.includes('2027') ? emptyDashboard : populated)
    vi.spyOn(api, 'updateTransaction').mockResolvedValue(expense)
    render(<App />)
    expect(await screen.findByLabelText('Displayed dashboard range')).toHaveTextContent('All time')
    fireEvent.change(screen.getByLabelText('Start date'), { target: { value: '2026-11-01' } })
    fireEvent.change(screen.getByLabelText('End date'), { target: { value: '2026-11-30' } })
    expect(screen.getByLabelText('Displayed dashboard range')).toHaveTextContent('All time')
    fireEvent.click(screen.getByRole('button', { name: 'Apply range' }))
    await waitFor(() => expect(screen.getByLabelText('Displayed dashboard range')).toHaveTextContent('2026-11-01 through 2026-11-30'))
    expect(within(screen.getByRole('region', { name: 'Largest expenses' })).getByText('Boundary expense')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Analytics' }))
    expect(screen.getByLabelText('Start date')).toHaveValue('2026-11-01')
    expect(screen.getByLabelText('Displayed dashboard range')).toHaveTextContent('2026-11-30')
    fireEvent.click(screen.getByRole('button', { name: 'Transactions' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Boundary expense' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save transaction' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    await waitFor(() => expect(api.dashboard).toHaveBeenLastCalledWith('start_date=2026-11-01&end_date=2026-11-30'))
    fireEvent.click(screen.getByRole('button', { name: 'Overview' }))
    expect(screen.getByLabelText('Displayed dashboard range')).toHaveTextContent('2026-11-01 through 2026-11-30')
    fireEvent.change(screen.getByLabelText('Start date'), { target: { value: '2027-01-01' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply range' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Start date must be on or before end date')
    fireEvent.change(screen.getByLabelText('End date'), { target: { value: '2027-01-31' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply range' }))
    expect(await screen.findByText('No transactions in the displayed range. Clear the range to see your full ledger.')).toBeInTheDocument()
    expect(screen.getByText('No eligible expenses in this range.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Explore demo' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Clear range' }))
    await waitFor(() => expect(screen.getByLabelText('Displayed dashboard range')).toHaveTextContent('All time'))
  })
  it('opens Review Other with Other applied on page one', async () => {
    mockAppData()
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Settings' }))
    fireEvent.click(screen.getByRole('button', { name: 'Review transactions categorized as Other' }))
    expect(await screen.findByLabelText('Filter by category')).toHaveValue('Other')
    await waitFor(() => {
      const query = new URLSearchParams(vi.mocked(api.transactions).mock.lastCall?.[0])
      expect(query.get('category')).toBe('Other')
      expect(query.get('page')).toBe('1')
    })
    expect(screen.getByText('No matching transactions')).toBeInTheDocument()
  })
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

  it('opens the recurring pattern review with detected evidence', async () => {
    mockAppData()
    vi.mocked(api.recurring).mockResolvedValue([{
      merchant: 'FICTIONAL STREAM',
      typical_amount_cents: -1599,
      detected_amount_cents: -1599,
      frequency: 'monthly',
      detected_frequency: 'monthly',
      amount_overridden: false,
      cadence_overridden: false,
      review_status: 'pending',
      last_observed: '2026-10-05',
      next_expected: '2026-11-05',
      confidence: 'medium',
      occurrences: 3,
      evidence: '3 similar charges spaced 31 and 30 days apart',
    }])
    render(<App />)

    fireEvent.click(await screen.findByRole('button', { name: 'Recurring' }))
    fireEvent.click(screen.getByRole('button', { name: 'Review pattern' }))

    expect(screen.getByRole('dialog', { name: 'Review recurring pattern' })).toBeInTheDocument()
    const dialog = screen.getByRole('dialog', { name: 'Review recurring pattern' })
    expect(within(dialog).getByText('3 similar charges spaced 31 and 30 days apart')).toBeInTheDocument()
    expect(within(dialog).getByText('Nov 5, 2026')).toBeInTheDocument()
  })

  it('counts active duplicate alerts and opens a side-by-side comparison', async () => {
    mockAppData()
    vi.mocked(api.duplicates).mockResolvedValue([{
      transaction_ids: [11, 12],
      merchant: 'FICTIONAL CAFE',
      amount_cents: -875,
      dates: ['2026-11-20', '2026-11-20'],
      confidence: 'high',
      evidence: 'Same merchant, amount, account, and same day',
      dismissed: false,
    }])
    vi.spyOn(api, 'compareDuplicate').mockResolvedValue({
      transaction_ids: [11, 12], merchant: 'FICTIONAL CAFE', amount_cents: -875,
      dates: ['2026-11-20', '2026-11-20'], confidence: 'high',
      evidence: 'Same merchant, amount, account, and same day', dismissed: false,
      records: [
        { id: 11, description: 'Fictional Cafe', date: '2026-11-20', amount_cents: -875, account: 'Checking' },
        { id: 12, description: 'Fictional Cafe', date: '2026-11-20', amount_cents: -875, account: 'Checking' },
      ],
    })
    render(<App />)

    const alerts = await screen.findByRole('button', { name: 'Alerts' })
    await waitFor(() => expect(alerts).toHaveTextContent('1'))
    fireEvent.click(alerts)
    fireEvent.click(screen.getByRole('button', { name: 'Compare records' }))

    expect(await screen.findByRole('dialog', { name: 'Compare potential duplicate' })).toBeInTheDocument()
    expect(screen.getAllByText('Fictional Cafe')).toHaveLength(2)
  })
})
