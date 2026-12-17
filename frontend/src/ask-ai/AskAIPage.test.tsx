import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import { api } from '../lib/api'
import { AskAIPage } from './AskAIPage'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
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
  render(<AskAIPage askQuestion={api.askQuestion} askPreset={api.askPreset}/>)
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
  render(<AskAIPage askQuestion={api.askQuestion} askPreset={api.askPreset}/>)
  fireEvent.click(screen.getByRole('button', { name: 'Compare two periods' }))
  expect((screen.getByLabelText('Question') as HTMLTextAreaElement).value).toContain('Compare')
  fireEvent.click(screen.getByRole('button', { name: 'What is compound interest?' }))
  fireEvent.click(screen.getByRole('button', { name: 'Ask local AI' }))
  expect(await screen.findByRole('region', { name: 'General education' })).toHaveTextContent('earlier interest')
  expect(ask).toHaveBeenCalledWith('What is compound interest?')
  expect(screen.queryByRole('region', { name: 'Ledger answer' })).not.toBeInTheDocument()
})
