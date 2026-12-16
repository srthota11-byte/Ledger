import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import { api } from '../lib/api'
import { AskAIPage } from './AskAIPage'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

it('edits a confirmed baseline, compares a savings reallocation, and handles an empty month', async () => {
  const ask = vi.spyOn(api, 'askQuestion')
  const empty = {
    range: { start_date: '2024-03-01', end_date: '2024-03-31' },
    expenses_cents: '0', refunds_cents: '0', refund_reversals_cents: '0',
    net_spending_cents: '0', transfers_in_cents: '0', transfers_out_cents: '0',
    unresolved_credit_cents: '0', unresolved_credit_count: 0, excluded_activity_count: 0,
    unconfirmed_expenses_cents: '0', unconfirmed_expense_count: 0, categories: [],
  }
  const baseline = vi.spyOn(api, 'budgetBaseline').mockResolvedValueOnce({
    ...empty, range: { start_date: '2024-02-01', end_date: '2024-02-29' },
    expenses_cents: '801', refunds_cents: '140', refund_reversals_cents: '3',
    net_spending_cents: '664', transfers_in_cents: '200', transfers_out_cents: '100',
    unresolved_credit_cents: '27', unresolved_credit_count: 1,
    unconfirmed_expenses_cents: '234', unconfirmed_expense_count: 1,
    categories: [{
      category: 'Dining', expenses_cents: '801', refunds_cents: '140',
      refund_reversals_cents: '3', net_spending_cents: '664',
    }],
  }).mockResolvedValueOnce(empty)
  const base = {
    income_cents: '1200', savings_cents: '701', spending_cents: '567',
    allocated_cents: '1268', remaining_cents: '-68',
    limits: [{ category: 'Dining', limit_cents: '567' }],
  }
  const calculate = vi.spyOn(api, 'calculateBudget').mockResolvedValueOnce({
    base, scenario: {
      ...base, spending_cents: '448', savings_cents: '820',
      limits: [{ category: 'Dining', limit_cents: '448' }],
    },
  }).mockResolvedValueOnce({
    base: {
      ...base, spending_cents: '1', allocated_cents: '702', remaining_cents: '498',
      limits: [{ category: 'Groceries', limit_cents: '1' }],
    }, scenario: null,
  })

  render(<AskAIPage/>)
  const budget = within(screen.getByRole('region', { name: 'Monthly budget draft' }))
  const change = (name: string, value: string) =>
    fireEvent.change(budget.getByLabelText(name), { target: { value } })
  change('Baseline month', '2024-02')
  fireEvent.click(budget.getByRole('button', { name: 'Load baseline month' }))
  expect(await budget.findByLabelText('Dining limit ($)')).toHaveValue('8.01')
  expect(budget.getByText('Unconfirmed expenses (1)')).toBeInTheDocument()
  expect(budget.getByText('Unresolved credits (1)')).toBeInTheDocument()
  expect(baseline).toHaveBeenCalledWith('2024-02')
  change('Monthly take-home income ($)', '12')
  change('Target savings ($)', '7.01')
  change('Dining limit ($)', '5.67')
  change('Move from category', 'Dining')
  change('Amount to move to savings ($)', '5.68')
  fireEvent.click(budget.getByRole('button', { name: 'Calculate budget' }))
  expect(await budget.findByRole('alert')).toHaveTextContent('within the selected category')
  expect(calculate).not.toHaveBeenCalled()
  change('Amount to move to savings ($)', '1.19')
  fireEvent.click(budget.getByRole('button', { name: 'Calculate budget' }))
  const table = within(await budget.findByRole('table', { name: 'Draft and savings scenario' }))
  expect(table.getAllByText('Over budget by $0.68')).toHaveLength(2)
  expect(table.getByRole('row', { name: 'Dining $5.67 $4.48' })).toBeInTheDocument()
  expect(table.getByText('$8.20')).toBeInTheDocument()
  expect(calculate).toHaveBeenCalledWith({
    income_cents: '1200', target_savings_cents: '701',
    limits: [{ category: 'Dining', limit_cents: '567' }],
    scenario: { category: 'Dining', move_cents: '119' },
  })

  change('Baseline month', '2024-03')
  fireEvent.click(budget.getByRole('button', { name: 'Load baseline month' }))
  expect(await budget.findByText(/No confirmed expenses/)).toBeInTheDocument()
  expect(budget.queryByRole('table')).not.toBeInTheDocument()
  change('New category', 'Groceries')
  fireEvent.click(budget.getByRole('button', { name: 'Add category' }))
  change('Groceries limit ($)', '.01')
  fireEvent.click(budget.getByRole('button', { name: 'Calculate budget' }))
  expect(await budget.findByText('$4.98 unallocated')).toBeInTheDocument()
  expect(calculate).toHaveBeenLastCalledWith({
    income_cents: '1200', target_savings_cents: '701',
    limits: [{ category: 'Groceries', limit_cents: '1' }], scenario: null,
  })
  expect(ask).not.toHaveBeenCalled()
})

it('shows backend dates and separate totals when Ollama is unavailable and a preset is used', async () => {
  const ask = vi.spyOn(api, 'askQuestion').mockResolvedValue({
    kind: 'unavailable', reason: 'runtime', message: 'The local AI model is unavailable. Use presets.',
  })
  const runPreset = vi.spyOn(api, 'askPreset').mockResolvedValue({
    kind: 'ledger', operation: 'category',
    periods: [{
      range: { start_date: '2026-11-01', end_date: '2026-11-30' },
      expenses_cents: '1101', refunds_cents: '1240', refund_reversals_cents: '1',
      net_spending_cents: '-138', transfers_in_cents: '255', transfers_out_cents: '0',
      unresolved_credit_cents: '32', unresolved_credit_count: 1, excluded_activity_count: 0,
      categories: [{
        category: 'Fictional food', expenses_cents: '1101', refunds_cents: '1240',
        refund_reversals_cents: '1', net_spending_cents: '-138',
      }],
    }],
  })
  render(<AskAIPage/>)
  fireEvent.click(screen.getByRole('button', { name: 'Spending by category' }))
  expect((screen.getByLabelText('Question') as HTMLTextAreaElement).value).toContain('YYYY-MM-DD')
  fireEvent.click(screen.getByRole('button', { name: 'Ask local AI' }))
  expect(await screen.findByText(/local AI model is unavailable/)).toBeInTheDocument()
  expect(ask).toHaveBeenCalledTimes(1)
  fireEvent.change(screen.getByLabelText('Start date'), { target: { value: '2026-11-01' } })
  fireEvent.change(screen.getByLabelText('End date'), { target: { value: '2026-11-30' } })
  fireEvent.click(screen.getByRole('button', { name: 'Run preset query' }))
  const answer = await screen.findByRole('region', { name: 'Ledger answer' })
  expect(answer).toHaveTextContent('2026-11-01 through 2026-11-30')
  for (const label of ['Expenses', 'Refunds', 'Transfers in', 'Unresolved credits (1)']) {
    expect(within(answer).getAllByText(label).length).toBeGreaterThan(0)
  }
  expect(answer).toHaveTextContent('-$1.38')
  expect(runPreset).toHaveBeenCalledWith('category', {
    start_date: '2026-11-01', end_date: '2026-11-30',
  }, undefined)
  expect(ask).toHaveBeenCalledTimes(1)
})

it('labels general education separately and offers a comparison starter', async () => {
  const ask = vi.spyOn(api, 'askQuestion').mockResolvedValue({
    kind: 'education', topic: 'compound_interest', title: 'Compound interest',
    message: 'Interest can accrue on earlier interest.',
  })
  render(<AskAIPage/>)
  fireEvent.click(screen.getByRole('button', { name: 'Compare two periods' }))
  expect((screen.getByLabelText('Question') as HTMLTextAreaElement).value).toContain('Compare')
  fireEvent.click(screen.getByRole('button', { name: 'What is compound interest?' }))
  fireEvent.click(screen.getByRole('button', { name: 'Ask local AI' }))
  expect(await screen.findByRole('region', { name: 'General education' })).toHaveTextContent('earlier interest')
  expect(ask).toHaveBeenCalledWith('What is compound interest?')
  expect(screen.queryByRole('region', { name: 'Ledger answer' })).not.toBeInTheDocument()
})
