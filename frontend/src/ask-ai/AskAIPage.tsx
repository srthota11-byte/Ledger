import { useRef, useState } from 'react'
import { Send } from 'lucide-react'

import type { AskResult, SpendingOperation, SpendingPeriod, SpendingRange } from '../types'

const EMPTY_RANGE = { start_date: '', end_date: '' }
const STARTERS = [
  ['Spending by category', 'Show spending by category from YYYY-MM-DD to YYYY-MM-DD'],
  ['Compare two periods', 'Compare spending from YYYY-MM-DD to YYYY-MM-DD with YYYY-MM-DD to YYYY-MM-DD'],
  ['What is compound interest?', 'What is compound interest?'],
] as const

function money(cents: string) {
  const exact = BigInt(cents)
  const absolute = exact < 0n ? -exact : exact
  return `${exact < 0n ? '-' : ''}$${(absolute / 100n).toLocaleString('en-US')}.${String(absolute % 100n).padStart(2, '0')}`
}

function RangeFields({ label, range, change, prefix = '' }: {
  label: string
  range: SpendingRange
  change: (range: SpendingRange) => void
  prefix?: string
}) {
  return <fieldset className="ask-range">
    <legend>{label}</legend>
    <label>{prefix}Start date<input type="date" required value={range.start_date}
      onChange={event => change({ ...range, start_date: event.target.value })}/></label>
    <label>{prefix}End date<input type="date" required value={range.end_date}
      onChange={event => change({ ...range, end_date: event.target.value })}/></label>
  </fieldset>
}

function SpendingBreakdown({ period, title }: { period: SpendingPeriod; title: string }) {
  const figures = [
    ['Expenses', period.expenses_cents],
    ['Refunds', period.refunds_cents],
    ['Refund reversals', period.refund_reversals_cents],
    ['Net spending', period.net_spending_cents],
    ['Transfers in', period.transfers_in_cents],
    ['Transfers out', period.transfers_out_cents],
    [`Unresolved credits (${period.unresolved_credit_count})`, period.unresolved_credit_cents],
  ]
  return <div className="ask-period">
    <h3>{title}</h3>
    <p><time dateTime={period.range.start_date}>{period.range.start_date}</time> through <time dateTime={period.range.end_date}>{period.range.end_date}</time> inclusive</p>
    <dl className="ask-figures">{figures.map(([label, cents]) => <div key={label}><dt>{label}</dt><dd>{money(cents)}</dd></div>)}</dl>
    {!!period.excluded_activity_count && <p>Other activity excluded from spending ({period.excluded_activity_count}).</p>}
    {period.categories.length ? <div className="ask-table" tabIndex={0} role="region" aria-label={`Categories for ${title}`}>
      <table>
        <caption>Spending by category</caption>
        <thead><tr><th scope="col">Category</th><th scope="col">Expenses</th><th scope="col">Refunds</th><th scope="col">Reversals</th><th scope="col">Net spending</th></tr></thead>
        <tbody>{period.categories.map(row => <tr key={row.category}>
          <th scope="row">{row.category}</th><td>{money(row.expenses_cents)}</td>
          <td>{money(row.refunds_cents)}</td><td>{money(row.refund_reversals_cents)}</td>
          <td>{money(row.net_spending_cents)}</td>
        </tr>)}</tbody>
      </table>
    </div> : <p>No expense or refund records in this range.</p>}
  </div>
}

function Answer({ result }: { result: AskResult }) {
  if (result.kind === 'unavailable' || result.kind === 'clarification') {
    return <div className="panel ask-panel" role="status">
      <h2>{result.kind === 'unavailable' ? 'Local AI unavailable' : 'More detail needed'}</h2>
      <p>{result.message}</p>
    </div>
  }
  if (result.kind === 'education') {
    return <section className="panel ask-panel" aria-label="General education" aria-live="polite">
      <h2>General education</h2><h3>{result.title}</h3><p>{result.message}</p>
    </section>
  }
  return <section className="panel ask-panel" aria-label="Ledger answer" aria-live="polite">
    <h2>Ledger answer</h2>
    <p>Net spending is expenses minus refunds plus refund reversals. Transfers and unresolved credits are listed separately.</p>
    {result.periods.map((period, index) =>
      <SpendingBreakdown key={index} period={period} title={result.operation === 'compare' ? `Period ${index + 1}` : 'Selected period'}/>
    )}
    {result.change && <div className="ask-period">
      <h3>Change from period 1 to period 2</h3>
      <dl className="ask-figures">
        <div><dt>Expense change</dt><dd>{money(result.change.expenses_cents)}</dd></div>
        <div><dt>Net spending change</dt><dd>{money(result.change.net_spending_cents)}</dd></div>
      </dl>
    </div>}
  </section>
}

type AskAIProps = {
  askQuestion?: (question: string) => Promise<AskResult>
  askPreset: (operation: SpendingOperation, first: SpendingRange, second?: SpendingRange) => Promise<AskResult>
  comparison?: [SpendingRange, SpendingRange]
}

export function AskAIPage({ askQuestion, askPreset, comparison }: AskAIProps) {
  const [question, setQuestion] = useState('')
  const [operation, setOperation] = useState<SpendingOperation>(comparison ? 'compare' : 'category')
  const [first, setFirst] = useState(comparison?.[0] ?? EMPTY_RANGE)
  const [second, setSecond] = useState(comparison?.[1] ?? EMPTY_RANGE)
  const [busy, setBusy] = useState<'question' | 'preset' | null>(null)
  const [result, setResult] = useState<AskResult | null>(null)
  const [error, setError] = useState('')
  const input = useRef<HTMLTextAreaElement>(null)

  const run = async (mode: 'question' | 'preset') => {
    if (busy || (mode === 'question' && !askQuestion)) return
    setError('')
    setResult(null)
    if (mode === 'preset' && (first.start_date > first.end_date
        || (operation === 'compare' && second.start_date > second.end_date))) {
      setError('Each start date must be on or before its end date.')
      return
    }
    setBusy(mode)
    try {
      setResult(mode === 'question' && askQuestion
        ? await askQuestion(question.trim())
        : await askPreset(operation, first, operation === 'compare' ? second : undefined))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : askQuestion ? 'Could not reach the local Ledger API.' : 'Could not calculate the preset.')
    } finally {
      setBusy(null)
    }
  }

  return <div className="page-stack ask-page">
    <header className="page-heading"><div><h1>Ask AI</h1><p>{askQuestion ? 'Ask about your spending or learn a financial concept. Only your question is sent to the local model.' : 'Compare spending using the fictional transactions bundled with this demo.'}</p></div></header>
    {askQuestion && <section className="panel ask-panel" aria-label="Ask a question">
      <form className="ask-form" onSubmit={event => { event.preventDefault(); void run('question') }}>
        <label htmlFor="ask-question">Question</label>
        <textarea id="ask-question" ref={input} value={question} required maxLength={500} rows={3}
          disabled={busy !== null} onChange={event => setQuestion(event.target.value)}
          placeholder="For spending questions, specify dates in YYYY-MM-DD format."/>
        <div className="ask-actions">{STARTERS.map(([label, example]) => <button
          type="button" className="button secondary" key={label} disabled={busy !== null}
          onClick={() => { setQuestion(example); input.current?.focus() }}>{label}</button>)}</div>
        <button className="button primary" disabled={busy !== null || !question.trim()}><Send size={16}/>Ask local AI</button>
      </form>
    </section>}
    {busy && <p role="status">{busy === 'question' ? 'Checking the question with local AI…' : 'Calculating from Ledger…'}</p>}
    {error && <p className="form-error" role="alert">{error}</p>}
    {askQuestion && result && <Answer result={result}/>}
    <section className="panel ask-panel" aria-labelledby="ask-presets">
      <h2 id="ask-presets">Spending presets</h2>
      <p>{askQuestion ? 'Choose dates to query Ledger directly. Presets work without Ollama.' : 'Use the two complete months below or choose inclusive dates to run a different query.'}</p>
      <form className="ask-form" onSubmit={event => { event.preventDefault(); void run('preset') }}>
        <label>Query<select value={operation} disabled={busy !== null}
          onChange={event => setOperation(event.target.value === 'compare' ? 'compare' : 'category')}>
          <option value="category">Spending by category</option><option value="compare">Compare two periods</option>
        </select></label>
        <RangeFields label={operation === 'compare' ? 'Period 1' : 'Date range'} range={first} change={setFirst}/>
        {operation === 'compare' && <RangeFields label="Period 2" range={second} change={setSecond} prefix="Period 2 "/>}
        <button type="submit" className="button secondary" disabled={busy !== null}>Run preset query</button>
      </form>
    </section>
    {!askQuestion && result && <Answer result={result}/>}
  </div>
}
