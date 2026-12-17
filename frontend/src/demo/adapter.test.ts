import { expect, it } from 'vitest'
import { demo } from './adapter'
import { demoMonths } from './fixture'

it('reconciles the two complete months across Overview, Transactions, and spending presets', async () => {
  const combined = await demo.dashboard()
  const comparison = await demo.askPreset('compare', ...demoMonths)
  if (comparison.kind !== 'ledger') throw new Error('Expected a ledger comparison')
  expect(combined.monthly_spending.map(item => item.month)).toEqual(['2026-10', '2026-11'])
  expect(combined.monthly_spending.map(item => item.amount_cents)).toEqual([209263, 230402])
  expect(comparison.change?.net_spending_cents).toBe('21139')
  expect(combined.expense_cents).toBe(439665)
  expect(combined.income_cents - combined.expense_cents).toBe(combined.net_cash_flow_cents)
  expect(combined.spending_by_category.reduce((cents, item) => cents + item.amount_cents, 0)).toBe(combined.expense_cents)
  for (const [index, range] of demoMonths.entries()) {
    const query = new URLSearchParams(range).toString()
    const [overview, transactions, breakdown] = await Promise.all([
      demo.dashboard(query), demo.transactions(query), demo.askPreset('category', range),
    ])
    if (breakdown.kind !== 'ledger') throw new Error('Expected a category breakdown')
    expect(transactions.total).toBe(17)
    expect(transactions.items.at(0)?.date).toBe(range.end_date)
    expect(transactions.items.at(-1)?.date).toBe(range.start_date)
    const expenseAndRefundCents = transactions.items
      .filter(item => item.kind === 'expense' || item.kind === 'refund')
      .reduce((cents, item) => cents - item.amount_cents, 0)
    expect(overview.expense_cents).toBe(expenseAndRefundCents)
    expect(comparison.periods[index]).toEqual(breakdown.periods[0])
    expect(breakdown.periods[0].net_spending_cents).toBe(String(expenseAndRefundCents))
    expect(breakdown.periods[0].categories.reduce((cents, item) => cents + Number(item.net_spending_cents), 0))
      .toBe(expenseAndRefundCents)
    expect(breakdown.periods[0].unresolved_credit_cents).toBe(String(overview.unresolved_credit_cents))
  }
})
