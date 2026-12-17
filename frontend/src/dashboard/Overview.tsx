import type { ReactNode } from 'react'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { formatCents } from '../lib/money'
import { TransactionRow } from '../transactions/TransactionRow'
import type { Dashboard } from '../types'

const COLORS = Array.from({ length: 6 }, (_, index) => `var(--chart-${index + 1})`)

function monthLabel(value: string) {
  return new Intl.DateTimeFormat('en-US', { month: 'short' }).format(new Date(`${value}-02T12:00:00`))
}

function MetricCard({ label, cents, type, note }: { label: string; cents: number; type: 'income' | 'expense' | 'net'; note: string }) {
  return <article className={`metric-card ${type}`}>
    <div className="metric-top"><span>{label}</span></div>
    <strong>{formatCents(cents)}</strong>
    <small>{note}</small>
  </article>
}

export function Overview({ data, onViewTransactions, children }: { data: Dashboard; onViewTransactions: () => void; children?: ReactNode }) {
  const chartData = data.monthly_spending.map(item => ({ ...item, label: monthLabel(item.month), amount: item.amount_cents / 100 }))
  return <div className="page-stack">
    <section className="metric-grid">
      <MetricCard label="Net cash flow" cents={data.net_cash_flow_cents} type="net" note={data.net_cash_flow_cents >= 0 ? 'You kept more than you spent' : 'Expenses exceeded income'} />
      <MetricCard label="Income" cents={data.income_cents} type="income" note="Money coming in" />
      <MetricCard label="Expenses" cents={data.expense_cents} type="expense" note="After recorded refunds" />
    </section>
    {children}
    <section className="dashboard-grid">
      <article className="panel trend-panel">
        <div className="panel-heading"><div><h3>Monthly spending</h3></div><span className="panel-kicker">{formatCents(data.expense_cents, true)} total</span></div>
        <div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><AreaChart data={chartData} margin={{ top: 14, right: 6, left: 0, bottom: 0 }}><CartesianGrid strokeDasharray="3 5" vertical={false} stroke="var(--line)"/><XAxis dataKey="label" axisLine={false} tickLine={false} tick={{ fill: 'var(--muted)', fontSize: 16 }}/><YAxis axisLine={false} tickLine={false} tickFormatter={value => `$${value}`} tick={{ fill: 'var(--muted)', fontSize: 16 }}/><Tooltip formatter={(value) => formatCents(Number(value) * 100)} contentStyle={{ border: '1px solid var(--line)', borderRadius: 12, boxShadow: 'var(--shadow)' }}/><Area type="monotone" dataKey="amount" stroke="var(--green)" strokeWidth={2.5} fill="none" /></AreaChart></ResponsiveContainer></div>
      </article>
      <article className="panel category-panel">
        <div className="panel-heading"><div><h3>By category</h3></div></div>
        <div className="category-legend" aria-label="Spending by category">{data.spending_by_category.map((item, index) => <div key={item.category}><i style={{ background: COLORS[index % COLORS.length] }} /><span>{item.category}</span><strong>{formatCents(item.amount_cents)}</strong></div>)}</div>
        <p className="filter-help">{data.spending_by_category.length} groups</p>
      </article>
    </section>
    <section className="panel recent-panel"><div className="panel-heading"><div><h3>Recent transactions</h3></div><button className="text-button" onClick={onViewTransactions}>View all</button></div><div>{data.recent_transactions.map(item => <TransactionRow key={item.id} transaction={item} />)}</div></section>
    <section className="panel recent-panel" aria-label="Largest expenses"><div className="panel-heading"><div><h3>Largest expenses</h3></div><span className="panel-kicker">Up to five expenses in the displayed range</span></div>{data.largest_expenses.length ? data.largest_expenses.map(item => <TransactionRow key={item.id} transaction={item}/>) : <p className="mini-empty">No eligible expenses in this range.</p>}</section>
  </div>
}
