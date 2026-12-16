import { useState } from 'react'

import { api } from '../lib/api'
import { formatExactCents as money } from '../lib/money'
import type { BudgetBaseline, BudgetComparison } from '../types'

type Limit = { category: string; historical: string; dollars: string }

function cents(dollars: string): string {
  if (!/^(?:[0-9]{1,28}(?:\.[0-9]{0,2})?|\.[0-9]{1,2})$/.test(dollars)) {
    throw new Error('Enter amounts in dollars with up to two decimal places.')
  }
  const [whole, fraction = ''] = dollars.split('.')
  return (BigInt(whole || '0') * 100n + BigInt(fraction.padEnd(2, '0'))).toString()
}

function dollars(cents: string): string {
  return cents.padStart(3, '0').replace(/([0-9]{2})$/, '.$1')
}

function BaselineActivity({ baseline }: { baseline: BudgetBaseline }) {
  const figures = [
    ['Confirmed expenses', baseline.expenses_cents],
    ['Refunds', baseline.refunds_cents],
    ['Refund reversals', baseline.refund_reversals_cents],
    ['Transfers in', baseline.transfers_in_cents],
    ['Transfers out', baseline.transfers_out_cents],
    [`Unresolved credits (${baseline.unresolved_credit_count})`, baseline.unresolved_credit_cents],
    [`Unconfirmed expenses (${baseline.unconfirmed_expense_count})`, baseline.unconfirmed_expenses_cents],
  ]
  return <div className="ask-period">
    <h3>Baseline activity</h3>
    <p>{baseline.range.start_date} through {baseline.range.end_date} inclusive</p>
    <dl className="ask-figures">{figures.map(([label, amount]) =>
      <div key={label}><dt>{label}</dt><dd>{money(amount)}</dd></div>)}</dl>
    {baseline.expenses_cents === '0' && <p>No confirmed expenses in this month. Add categories to build a draft from scratch.</p>}
  </div>
}

function Comparison({ comparison, range }: { comparison: BudgetComparison; range: BudgetBaseline['range'] }) {
  const { base, scenario } = comparison
  const rows = [
    { label: 'Monthly take-home income', base: base.income_cents, scenario: scenario?.income_cents },
    ...base.limits.map((row, index) => ({
      label: row.category, base: row.limit_cents, scenario: scenario?.limits[index].limit_cents,
    })),
    { label: 'Planned spending', base: base.spending_cents, scenario: scenario?.spending_cents },
    { label: 'Planned savings', base: base.savings_cents, scenario: scenario?.savings_cents },
    { label: 'Total allocated', base: base.allocated_cents, scenario: scenario?.allocated_cents },
  ]
  function remaining(value: string) {
    const amount = BigInt(value)
    return amount < 0n ? `Over budget by ${money(String(-amount))}` : `${money(value)} unallocated`
  }
  return <div className="ask-table budget-comparison" role="region" tabIndex={0}
    aria-label="Budget comparison" aria-live="polite">
    <table>
      <caption>{scenario ? 'Draft and savings scenario' : 'Draft totals'}</caption>
      <thead><tr><th scope="col">Allocation</th><th scope="col">Draft</th>
        {scenario && <th scope="col">Savings scenario</th>}</tr></thead>
      <tbody>
        {rows.map((row, index) => <tr key={index}><th scope="row">{row.label}</th>
          <td>{money(row.base)}</td>{row.scenario !== undefined && <td>{money(row.scenario)}</td>}</tr>)}
        <tr><th scope="row">Budget balance</th>
          <td>{remaining(base.remaining_cents)}</td>{scenario && <td>{remaining(scenario.remaining_cents)}</td>}</tr>
      </tbody>
    </table>
    <p>Baseline {range.start_date} through {range.end_date} inclusive.</p>
  </div>
}

export function BudgetDraft() {
  const [month, setMonth] = useState('')
  const [baseline, setBaseline] = useState<BudgetBaseline | null>(null)
  const [income, setIncome] = useState('')
  const [savings, setSavings] = useState('')
  const [limits, setLimits] = useState<Limit[]>([])
  const [newCategory, setNewCategory] = useState('')
  const [scenarioCategory, setScenarioCategory] = useState('')
  const [move, setMove] = useState('')
  const [comparison, setComparison] = useState<BudgetComparison | null>(null)
  const [busy, setBusy] = useState<'load' | 'calculate' | null>(null)
  const [error, setError] = useState('')

  async function load() {
    if (busy) return
    const today = new Date()
    const currentMonth = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}`
    if (!/^[0-9]{4}-(0[1-9]|1[0-2])$/.test(month) || month.startsWith('0000') || month >= currentMonth) {
      setError('Choose a completed calendar month.')
      return
    }
    setBusy('load')
    setError('')
    try {
      const result = await api.budgetBaseline(month)
      setBaseline(result)
      setLimits(result.categories.filter(row => row.expenses_cents !== '0').map(row => ({
        category: row.category, historical: row.expenses_cents, dollars: dollars(row.expenses_cents),
      })))
      setNewCategory('')
      setScenarioCategory('')
      setMove('')
      setComparison(null)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not load the baseline month.')
    } finally {
      setBusy(null)
    }
  }

  async function calculate() {
    if (busy) return
    setBusy('calculate')
    setError('')
    setComparison(null)
    try {
      const draftLimits = limits.map(row => ({ category: row.category, limit_cents: cents(row.dollars) }))
      const scenario = scenarioCategory ? { category: scenarioCategory, move_cents: cents(move) } : null
      if (scenario && (BigInt(scenario.move_cents) === 0n ||
        draftLimits.some(row => row.category === scenario.category && BigInt(scenario.move_cents) > BigInt(row.limit_cents)))) {
        throw new Error("Enter a positive amount within the selected category's limit.")
      }
      const result = await api.calculateBudget({
        income_cents: cents(income), target_savings_cents: cents(savings), limits: draftLimits, scenario,
      })
      setComparison(result)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not calculate the budget draft.')
    } finally {
      setBusy(null)
    }
  }

  function addCategory() {
    const category = newCategory.trim()
    if (!category) return
    if (limits.some(row => row.category.toLowerCase() === category.toLowerCase())) {
      setError('Each category can have one spending limit.')
      return
    }
    setLimits([...limits, { category, historical: '0', dollars: '0.00' }])
    setNewCategory('')
    setComparison(null)
    setError('')
  }

  return <section className="panel ask-panel budget-panel" aria-labelledby="budget-draft">
    <h2 id="budget-draft">Monthly budget draft</h2>
    <p>Use a completed calendar month for suggested limits. The draft stays on this page and works without Ollama.</p>
    <form className="ask-form" onSubmit={event => { event.preventDefault(); void load() }}>
      <label>Baseline month<input type="month" required value={month} disabled={busy !== null}
        onChange={event => setMonth(event.target.value)}/></label>
      <button className="button secondary" disabled={busy !== null}>Load baseline month</button>
    </form>
    {baseline && <>
      <BaselineActivity baseline={baseline}/>
      <form className="ask-form budget-editor" onSubmit={event => { event.preventDefault(); void calculate() }}
        onChange={() => { setComparison(null); setError('') }}>
        <fieldset className="ask-range" disabled={busy !== null}>
          <legend>Monthly plan</legend>
          <label>Monthly take-home income ($)<input inputMode="decimal" value={income} required
            onChange={event => setIncome(event.target.value)}/></label>
          <label>Target savings ($)<input inputMode="decimal" value={savings} required
            onChange={event => setSavings(event.target.value)}/></label>
        </fieldset>
        <fieldset className="ask-range budget-limits" disabled={busy !== null}>
          <legend>Category limits</legend>
          <p>Suggested limits use confirmed expenses before refunds. Unconfirmed expenses can be accounted for by editing the limits.</p>
          {limits.map(row => <div className="budget-limit" key={row.category}>
            <label>{row.category} limit ($)<input inputMode="decimal" value={row.dollars} required
              onChange={event => setLimits(limits.map(item => item.category === row.category
                ? { ...item, dollars: event.target.value } : item))}/></label>
            <span>Baseline {money(row.historical)}</span>
          </div>)}
          <div className="budget-limit">
            <label>New category<input value={newCategory} maxLength={80}
              onChange={event => setNewCategory(event.target.value)}
              onKeyDown={event => { if (event.key === 'Enter') { event.preventDefault(); addCategory() } }}/></label>
            <button type="button" className="button secondary" disabled={!newCategory.trim()}
              onClick={addCategory}>Add category</button>
          </div>
        </fieldset>
        {!!limits.length && <fieldset className="ask-range" disabled={busy !== null}>
          <legend>Optional savings scenario</legend>
          <label>Move from category<select value={scenarioCategory}
            onChange={event => setScenarioCategory(event.target.value)}>
            <option value="">No reallocation</option>
            {limits.map(row => <option key={row.category}>{row.category}</option>)}
          </select></label>
          {scenarioCategory && <label>Amount to move to savings ($)<input inputMode="decimal"
            value={move} required onChange={event => setMove(event.target.value)}/></label>}
        </fieldset>}
        <button className="button primary" disabled={busy !== null}>Calculate budget</button>
      </form>
    </>}
    {busy && <p role="status">{busy === 'load' ? 'Loading baseline month…' : 'Calculating budget…'}</p>}
    {error && <p role="alert" className="form-error">{error}</p>}
    {comparison && baseline && <Comparison comparison={comparison} range={baseline.range}/>}
  </section>
}
