import { FormEvent, useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle, ArrowDownRight, ArrowRight, ArrowUpRight, BarChart3, CalendarClock,
  CheckCircle2, ChevronLeft, ChevronRight, CircleDollarSign, LayoutDashboard,
  Menu, Moon, MoreHorizontal, Plus, Search, Settings, ShieldCheck, Sparkles,
  Sun, TrendingUp, Upload, WalletCards, X,
} from 'lucide-react'
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { ImportModal as CsvImportModal } from './import/ImportModal'
import { DashboardControls } from './dashboard/DashboardControls'
import { useDashboard } from './dashboard/useDashboard'
import { InsightsPage } from './insights/InsightsPage'
import { api } from './lib/api'
import { formatCents } from './lib/money'
import { useDialog } from './lib/useDialog'
import { SettingsPage } from './settings/SettingsPage'
import { defaultQuery, useTransactions } from './transactions/useTransactions'
import type { TransactionQuery } from './transactions/useTransactions'
import type { Dashboard, Duplicate, MerchantRule, Recurring, Transaction, TransactionPage } from './types'

type PageName = 'overview' | 'transactions' | 'analytics' | 'recurring' | 'alerts' | 'settings'
type Notice = { tone: 'success' | 'error'; message: string } | null

const COLORS = ['#193d31', '#d39a45', '#7e9b8e', '#b9694a', '#6c7a9b', '#aabf7c']

function savedThemeIsDark() {
  try { return typeof window !== 'undefined' && window.localStorage.getItem('ledger-theme') === 'dark' } catch { return false }
}

const NAV_ITEMS: Array<{ id: PageName; label: string; icon: typeof LayoutDashboard }> = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'transactions', label: 'Transactions', icon: WalletCards },
  { id: 'analytics', label: 'Analytics', icon: BarChart3 },
  { id: 'recurring', label: 'Recurring', icon: CalendarClock },
  { id: 'alerts', label: 'Alerts', icon: AlertTriangle },
  { id: 'settings', label: 'Settings', icon: Settings },
]

function monthLabel(value: string) {
  return new Intl.DateTimeFormat('en-US', { month: 'short' }).format(new Date(`${value}-02T12:00:00`))
}

function dateLabel(value: string) {
  return new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric' }).format(new Date(`${value}T12:00:00`))
}

function categoryTone(category: string) {
  const tones: Record<string, string> = {
    Groceries: 'sage', Subscriptions: 'gold', Income: 'green', Education: 'blue',
    Utilities: 'rust', 'Food and dining': 'rose', Shopping: 'violet',
  }
  return tones[category] ?? 'slate'
}

function EmptyLedger({ onDemo, onImport }: { onDemo: () => void; onImport: () => void }) {
  return <section className="empty-ledger">
    <div className="empty-orbit"><WalletCards size={30} /><span /><span /></div>
    <p className="eyebrow">Your private workspace</p>
    <h2>Make your money<br />make sense.</h2>
    <p>Import a bank CSV or explore Ledger with a clearly labeled fictional dataset. Everything stays on this computer.</p>
    <div className="empty-actions">
      <button className="button primary" onClick={onImport}><Upload size={17} /> Import transactions</button>
      <button className="button secondary" onClick={onDemo}><Sparkles size={17} /> Explore demo</button>
    </div>
    <div className="privacy-note"><ShieldCheck size={16} /><span>No bank login. No trackers. No cloud sync.</span></div>
  </section>
}

function MetricCard({ label, cents, type, note }: { label: string; cents: number; type: 'income' | 'expense' | 'net'; note: string }) {
  const Icon = type === 'income' ? ArrowDownRight : type === 'expense' ? ArrowUpRight : TrendingUp
  return <article className={`metric-card ${type}`}>
    <div className="metric-top"><span>{label}</span><span className="metric-icon"><Icon size={17} /></span></div>
    <strong>{formatCents(cents)}</strong>
    <small>{note}</small>
  </article>
}

function TransactionRow({ transaction, onEdit }: { transaction: Transaction; onEdit?: (transaction: Transaction) => void }) {
  return <div className="transaction-row">
    <div className={`merchant-mark ${categoryTone(transaction.category)}`}>{transaction.merchant_normalized.slice(0, 1)}</div>
    <div className="transaction-main">
      <strong>{transaction.description}</strong>
      <span>{dateLabel(transaction.date)} · {transaction.account ?? 'No account'}</span>
      {transaction.needs_review && <span className="review-label">Needs review</span>}
    </div>
    <span className={`category-chip ${categoryTone(transaction.category)}`}>{transaction.category}</span>
    <strong className={transaction.amount_cents > 0 ? 'money positive' : 'money'}>{formatCents(transaction.amount_cents)}</strong>
    {onEdit && <button className="icon-button subtle" aria-label={`Edit ${transaction.description}`} onClick={() => onEdit(transaction)}><MoreHorizontal size={18} /></button>}
  </div>
}

function Overview({ data, onNavigate }: { data: Dashboard; onNavigate: (page: PageName) => void }) {
  const chartData = data.monthly_spending.map(item => ({ ...item, label: monthLabel(item.month), amount: item.amount_cents / 100 }))
  return <div className="page-stack">
    <header className="page-heading"><div><p className="eyebrow">Financial snapshot</p><h1>Good evening.</h1><p>Here’s the shape of your money right now.</p></div></header>
    <section className="metric-grid">
      <MetricCard label="Income" cents={data.income_cents} type="income" note="Money coming in" />
      <MetricCard label="Expenses" cents={data.expense_cents} type="expense" note="After recorded refunds" />
      <MetricCard label="Net cash flow" cents={data.net_cash_flow_cents} type="net" note={data.net_cash_flow_cents >= 0 ? 'You kept more than you spent' : 'Expenses exceeded income'} />
    </section>
    <section className="dashboard-grid">
      <article className="panel trend-panel">
        <div className="panel-heading"><div><p className="eyebrow">Cash rhythm</p><h3>Monthly spending</h3></div><span className="panel-kicker">{formatCents(data.expense_cents, true)} total</span></div>
        <div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><AreaChart data={chartData} margin={{ top: 14, right: 6, left: -18, bottom: 0 }}><defs><linearGradient id="ledgerArea" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#193d31" stopOpacity={0.32}/><stop offset="100%" stopColor="#193d31" stopOpacity={0}/></linearGradient></defs><CartesianGrid strokeDasharray="3 5" vertical={false} stroke="var(--line)"/><XAxis dataKey="label" axisLine={false} tickLine={false} tick={{ fill: 'var(--muted)', fontSize: 12 }}/><YAxis axisLine={false} tickLine={false} tickFormatter={value => `$${value}`} tick={{ fill: 'var(--muted)', fontSize: 11 }}/><Tooltip formatter={(value) => formatCents(Number(value) * 100)} contentStyle={{ border: '1px solid var(--line)', borderRadius: 12, boxShadow: 'var(--shadow)' }}/><Area type="monotone" dataKey="amount" stroke="#193d31" strokeWidth={2.5} fill="url(#ledgerArea)" /></AreaChart></ResponsiveContainer></div>
      </article>
      <article className="panel category-panel">
        <div className="panel-heading"><div><p className="eyebrow">Where it went</p><h3>By category</h3></div></div>
        <div className="category-content"><div className="donut"><ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={data.spending_by_category} dataKey="amount_cents" nameKey="category" innerRadius={54} outerRadius={76} paddingAngle={3}>{data.spending_by_category.map((_, index) => <Cell key={index} fill={COLORS[index % COLORS.length]} />)}</Pie></PieChart></ResponsiveContainer><span><strong>{data.spending_by_category.length}</strong>groups</span></div><div className="category-legend">{data.spending_by_category.slice(0, 5).map((item, index) => <div key={item.category}><i style={{ background: COLORS[index % COLORS.length] }} /><span>{item.category}</span><strong>{formatCents(item.amount_cents)}</strong></div>)}</div></div>
      </article>
    </section>
    <section className="panel recent-panel"><div className="panel-heading"><div><p className="eyebrow">Latest activity</p><h3>Recent transactions</h3></div><button className="text-button" onClick={() => onNavigate('transactions')}>View all <ArrowRight size={15}/></button></div><div>{data.recent_transactions.map(item => <TransactionRow key={item.id} transaction={item} />)}</div></section>
    <section className="panel recent-panel" aria-label="Largest expenses"><div className="panel-heading"><div><p className="eyebrow">Largest outflows</p><h3>Largest expenses</h3></div><span className="panel-kicker">Up to five expenses in the displayed range</span></div>{data.largest_expenses.length ? data.largest_expenses.map(item => <TransactionRow key={item.id} transaction={item}/>) : <p className="mini-empty">No eligible expenses in this range.</p>}</section>
  </div>
}

export function TransactionsPage({ page: initialPage, categories, initialCategory = '', initialFilters = {}, onRefresh }: { page: TransactionPage; categories: string[]; initialCategory?: string; initialFilters?: Partial<TransactionQuery>; onRefresh: () => Promise<void> }) {
  const { data: page, query, pending, error, load, retry } = useTransactions(initialPage, initialCategory, initialFilters)
  const [draft, setDraft] = useState({ ...defaultQuery, category: initialCategory, ...initialFilters })
  const [rangeError, setRangeError] = useState('')
  const [editing, setEditing] = useState<Transaction | null>(null)
  const [adding, setAdding] = useState(false)
  const apply = (event: FormEvent) => {
    event.preventDefault()
    if (draft.start_date && draft.end_date && draft.start_date > draft.end_date) {
      setRangeError('Start date must be on or before end date. Change either date and apply again.')
      return
    }
    setRangeError(''); void load({ ...draft, page: 1 })
  }
  const clear = () => { setDraft(defaultQuery); setRangeError(''); void load(defaultQuery) }
  const saved = () => {
    setAdding(false); setEditing(null)
    void load(query)
    void onRefresh()
  }
  return <div className="page-stack">
    <header className="page-heading compact"><div><p className="eyebrow">Every detail, searchable</p><h1>Transactions</h1><p>{page.total} matching records · {query.sort === 'date_desc' ? 'Newest first' : query.sort === 'date_asc' ? 'Oldest first' : query.sort === 'amount_desc' ? 'Highest signed amount first' : 'Lowest signed amount first'}</p></div><button className="button primary" onClick={() => setAdding(true)}><Plus size={17}/> Add transaction</button></header>
    <form className="filter-bar transaction-filters" onSubmit={apply}>
      <label className="search-field"><Search size={17}/><input value={draft.search} onChange={e => setDraft({ ...draft, search: e.target.value })} placeholder="Search merchant or description" aria-label="Search transactions" /></label>
      <select value={draft.category} onChange={e => setDraft({ ...draft, category: e.target.value })} aria-label="Filter by category"><option value="">All categories</option>{categories.map(item => <option key={item}>{item}</option>)}</select>
      <label>Credit review<select value={draft.needs_review} onChange={e => setDraft({ ...draft, needs_review: e.target.value })}><option value="">All transactions</option><option value="true">Needs review — positive credits</option></select></label>
      <label>Start date<input type="date" value={draft.start_date} onChange={e => setDraft({ ...draft, start_date: e.target.value })}/></label>
      <label>End date<input type="date" value={draft.end_date} onChange={e => setDraft({ ...draft, end_date: e.target.value })}/></label>
      <label>Sort transactions<select value={draft.sort} onChange={e => {
        const sort = e.target.value
        setDraft({ ...draft, sort }); void load({ ...query, sort, page: 1 })
      }}><option value="date_desc">Newest first</option><option value="date_asc">Oldest first</option><option value="amount_desc">Highest signed amount first</option><option value="amount_asc">Lowest signed amount first</option></select></label>
      <button className="button secondary" type="submit">Apply filters</button><button className="button secondary" type="button" onClick={clear}>Clear filters</button>
      <p className="filter-help">Dates include both endpoints. Signed amounts: positive money in sorts above negative money out.</p>
    </form>
    <p className="filter-help" aria-label="Applied transaction filters">Applied: {query.search ? `search “${query.search}”` : 'all merchants'} · {query.category || 'all categories'} · {query.needs_review ? 'Needs review credits' : 'all review states'} · {query.start_date || 'any start date'} through {query.end_date || 'any end date'}</p>
    {rangeError && <p className="form-error" role="alert">{rangeError}</p>}
    {error && <div className="form-error" role="alert">{error} <button className="text-button" onClick={() => void retry()}>Retry transactions</button></div>}
    {pending && <p role="status">Loading transactions… Previous results remain visible until the request succeeds.</p>}
    <section className="panel transaction-panel" aria-label="Transaction results" aria-busy={pending}><div className="transaction-header"><span>Merchant</span><span>Category</span><span>Amount</span><span /></div>{page.items.length ? page.items.map(item => <TransactionRow key={item.id} transaction={item} onEdit={pending ? undefined : setEditing} />) : <div className="mini-empty"><Search size={24}/><strong>{query.search || query.category || query.needs_review || query.start_date || query.end_date ? 'No matching transactions' : 'No transactions yet'}</strong><span>{query.search || query.category || query.needs_review || query.start_date || query.end_date ? 'Clear or change your filters to find other records.' : 'Import a CSV or add your first transaction.'}</span></div>}<div className="pagination"><span>Page {page.page} of {page.pages} · {page.total} matching records</span><div><button className="icon-button" aria-label="Previous page" disabled={pending || page.page <= 1} onClick={() => void load({ ...query, page: page.page - 1 })}><ChevronLeft size={17}/></button><button className="icon-button" aria-label="Next page" disabled={pending || page.page >= page.pages} onClick={() => void load({ ...query, page: page.page + 1 })}><ChevronRight size={17}/></button></div></div></section>
    {(adding || editing) && <TransactionEditor transaction={editing} categories={categories} onClose={() => { setAdding(false); setEditing(null) }} onSaved={saved} />}
  </div>
}

function TransactionEditor({ transaction, categories, onClose, onSaved }: { transaction: Transaction | null; categories: string[]; onClose: () => void; onSaved: () => void }) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const dialog = useDialog(true, onClose, saving)
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setSaving(true); setError('')
    const values = Object.fromEntries(new FormData(event.currentTarget))
    const { amount, ...fields } = values
    const payload: Record<string, FormDataEntryValue | number> = { ...fields, amount_cents: Math.round(Number(amount) * 100) }
    if (!payload.category) delete payload.category
    if (!payload.kind) delete payload.kind
    if (transaction && !transaction.needs_review && payload.kind === transaction.kind) delete payload.kind
    try { if (transaction) await api.updateTransaction(transaction.id, payload); else await api.createTransaction(payload); onSaved() } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not save') } finally { setSaving(false) }
  }
  return <div className="modal-backdrop" role="presentation"><div ref={dialog} className="modal" role="dialog" aria-modal="true" aria-label={transaction ? 'Edit transaction' : 'Add transaction'}><div className="modal-heading"><div><p className="eyebrow">{transaction ? 'Update record' : 'Manual entry'}</p><h2>{transaction ? 'Edit transaction' : 'Add transaction'}</h2></div><button className="icon-button" disabled={saving} onClick={onClose} aria-label="Close"><X size={19}/></button></div><form className="form-grid" onSubmit={submit}><label className="full">Description<input name="description" required defaultValue={transaction?.description}/></label><label>Date<input name="date" type="date" required defaultValue={transaction?.date ?? new Date().toISOString().slice(0, 10)}/></label><label>Amount in dollars<input name="amount" type="number" step="0.01" required defaultValue={transaction ? transaction.amount_cents / 100 : ''} placeholder="-24.50"/></label><label>Category<select name="category" defaultValue={transaction?.category ?? ''}>{!transaction && <option value="">Automatic — use merchant rules</option>}{categories.map(item => <option key={item}>{item}</option>)}</select></label><label>Type<select name="kind" defaultValue={transaction?.needs_review ? '' : transaction?.kind ?? ''}>{transaction?.needs_review && <option value="">Needs review — keep unresolved</option>}{!transaction && <option value="">Automatic — infer from description and amount</option>}<option value="expense">Expense</option><option value="income">Income</option><option value="refund">Refund</option><option value="transfer">Transfer</option></select></label>{transaction?.needs_review && <p className="insight-note full">Positive credit needs review. Choose Income, Refund, or Transfer when known. Saving other fields keeps it unresolved. Older positive expense records are included without changing their stored type.</p>}<label className="full">Account<input name="account" defaultValue={transaction?.account ?? ''} placeholder="Checking"/></label><label className="full">Notes<textarea name="notes" defaultValue={transaction?.notes ?? ''} rows={3}/></label>{error && <p className="form-error full">{error}</p>}<div className="modal-actions full"><button type="button" className="button secondary" disabled={saving} onClick={onClose}>Cancel</button><button className="button primary" disabled={saving}>{saving ? 'Saving…' : 'Save transaction'}</button></div></form></div></div>
}

function AnalyticsPage({ data }: { data: Dashboard }) {
  return <div className="page-stack"><header className="page-heading"><div><p className="eyebrow">Patterns, not predictions</p><h1>Analytics</h1><p>A clear breakdown calculated only from your stored records.</p></div></header><section className="analytics-list panel"><div className="panel-heading"><div><p className="eyebrow">Category detail</p><h3>Spending distribution</h3></div></div>{data.spending_by_category.map((item, index) => { const max = data.spending_by_category[0]?.amount_cents || 1; return <div className="analytics-row" key={item.category}><span className="rank">{String(index + 1).padStart(2, '0')}</span><div><strong>{item.category}</strong><span className="progress"><i style={{ width: `${(item.amount_cents / max) * 100}%`, background: COLORS[index % COLORS.length] }}/></span></div><strong>{formatCents(item.amount_cents)}</strong></div>})}</section></div>
}

export default function App() {
  const [page, setPage] = useState<PageName>('overview')
  const dashboardState = useDashboard()
  const { data: dashboard, refreshApplied: refreshDashboard } = dashboardState
  const [transactions, setTransactions] = useState<TransactionPage | null>(null)
  const [categories, setCategories] = useState<string[]>([])
  const [merchantRules, setMerchantRules] = useState<MerchantRule[]>([])
  const [recurring, setRecurring] = useState<Recurring[]>([])
  const [duplicates, setDuplicates] = useState<Duplicate[]>([])
  const [loading, setLoading] = useState(true)
  const [notice, setNotice] = useState<Notice>(null)
  const [importing, setImporting] = useState(false)
  const [dark, setDark] = useState(savedThemeIsDark)
  const [mobileOpen, setMobileOpen] = useState(false)
  const mobileDialog = useDialog<HTMLElement>(mobileOpen, () => setMobileOpen(false))
  const [transactionCategory, setTransactionCategory] = useState('')
  const [transactionFilters, setTransactionFilters] = useState<Partial<TransactionQuery>>({})

  const refreshTransactionSummary = useCallback(async () => {
    try {
      const [, transactionData, recurringData, duplicateData] = await Promise.all([refreshDashboard(), api.transactions(), api.recurring(), api.duplicates()])
      setTransactions(transactionData); setRecurring(recurringData); setDuplicates(duplicateData)
    } catch (cause) { setNotice({ tone: 'error', message: cause instanceof Error ? cause.message : 'Could not refresh Overview and insights. Reload to try again.' }) }
  }, [refreshDashboard])
  const refreshInsights = useCallback(async () => {
    const [recurringData, duplicateData] = await Promise.all([api.recurring(), api.duplicates()])
    setRecurring(recurringData); setDuplicates(duplicateData)
  }, [])
  const refresh = useCallback(async () => {
    try {
      const [, transactionData, categoryData, ruleData, recurringData, duplicateData] = await Promise.all([refreshDashboard(), api.transactions(), api.categories(), api.merchantRules(), api.recurring(), api.duplicates()])
      setTransactions(transactionData); setCategories(categoryData); setMerchantRules(ruleData); setRecurring(recurringData); setDuplicates(duplicateData)
    } catch (cause) { setNotice({ tone: 'error', message: cause instanceof Error ? `${cause.message} Is the local API running?` : 'Could not reach the local API.' }) } finally { setLoading(false) }
  }, [refreshDashboard])
  useEffect(() => {
    const task = window.setTimeout(() => void refresh(), 0)
    return () => window.clearTimeout(task)
  }, [refresh])
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    try { window.localStorage.setItem('ledger-theme', dark ? 'dark' : 'light') } catch { /* storage can be unavailable in privacy modes */ }
  }, [dark])
  const activeLabel = useMemo(() => NAV_ITEMS.find(item => item.id === page)?.label, [page])
  const loadDemo = async () => { try { await api.loadDemo(); setNotice({ tone: 'success', message: 'Fictional demo data loaded.' }); await refresh() } catch (cause) { setNotice({ tone: 'error', message: cause instanceof Error ? cause.message : 'Could not load demo data.' }) } }
  const deleteAll = async () => { if (!window.confirm('Delete all transactions, import history, custom categories, merchant rules, and saved insight review decisions? Built-in categories will remain. This cannot be undone.')) return; await api.deleteAll(); setNotice({ tone: 'success', message: 'All local data and saved review decisions were deleted; built-in categories remain.' }); await refresh(); setPage('overview') }
  const createCategory = async (name: string) => { const created = await api.createCategory(name); setCategories(current => [...current, created.name].sort((left, right) => left.localeCompare(right))); setNotice({ tone: 'success', message: `${created.name} is ready to use.` }) }
  const createMerchantRule = async (input: { merchant: string; category: string }) => { const created = await api.createMerchantRule(input); setMerchantRules(current => [...current, created].sort((left, right) => left.merchant.localeCompare(right.merchant))); setNotice({ tone: 'success', message: `Future ${created.merchant} transactions will use ${created.category}.` }) }
  const updateMerchantRule = async (id: number, input: { merchant: string; category: string }) => { const updated = await api.updateMerchantRule(id, input); setMerchantRules(current => current.map(rule => rule.id === id ? updated : rule).sort((left, right) => left.merchant.localeCompare(right.merchant))); setNotice({ tone: 'success', message: `The ${updated.merchant} rule now applies to future transactions.` }) }
  const deleteMerchantRule = async (id: number) => { await api.deleteMerchantRule(id); setMerchantRules(current => current.filter(rule => rule.id !== id)); setNotice({ tone: 'success', message: 'Merchant rule deleted. Existing transactions were unchanged.' }) }
  const reviewOther = () => { setTransactionCategory('Other'); setTransactionFilters({}); setPage('transactions') }
  const reviewCredits = () => { setTransactionCategory(''); setTransactionFilters({ needs_review: 'true', ...dashboardState.range }); setPage('transactions') }
  const navigate = (target: PageName) => { setTransactionCategory(''); setTransactionFilters({}); setPage(target); setMobileOpen(false) }

  return <div className="app-shell">
    <aside ref={mobileDialog} role={mobileOpen ? "dialog" : undefined} aria-modal={mobileOpen || undefined} aria-label={mobileOpen ? "Navigation menu" : undefined} className={`sidebar ${mobileOpen ? 'open' : ''}`}><div className="brand"><div className="brand-mark"><span>L</span></div><div><strong>Ledger</strong><small>Private finance</small></div><button className="icon-button close-mobile" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X size={18}/></button></div><nav aria-label="Primary navigation">{NAV_ITEMS.map(item => <button key={item.id} className={page === item.id ? 'active' : ''} onClick={() => navigate(item.id)}><item.icon size={18}/><span>{item.label}</span>{item.id === 'alerts' && duplicates.length > 0 && <b>{duplicates.length}</b>}</button>)}</nav><div className="sidebar-foot"><div className="local-badge"><span className="pulse"/><div><strong>Local mode</strong><small>Data stays here</small></div></div><p>Ledger MVP · v0.1</p></div></aside>{mobileOpen && <button className="mobile-scrim" onClick={() => setMobileOpen(false)} aria-label="Close navigation"/>}
    <main className="main"><header className="topbar"><div className="topbar-left"><button className="icon-button menu-button" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu size={20}/></button><div><span>Workspace</span><strong>{activeLabel}</strong></div></div><div className="topbar-actions"><button className="icon-button theme-toggle" onClick={() => setDark(!dark)} aria-label={dark ? 'Use light theme' : 'Use dark theme'}>{dark ? <Sun size={18}/> : <Moon size={18}/>}</button><button className="button primary import-button" aria-label="Import CSV" onClick={() => setImporting(true)}><Upload size={16}/><span>Import CSV</span></button><div className="avatar">ST</div></div></header>
      {notice && <div className={`notice ${notice.tone}`}><span>{notice.tone === 'success' ? <CheckCircle2 size={17}/> : <AlertTriangle size={17}/>} {notice.message}</span><button onClick={() => setNotice(null)} aria-label="Dismiss"><X size={15}/></button></div>}
      <div className="page-content">{loading ? <div className="loading-state"><CircleDollarSign size={28}/><strong>Opening your ledger…</strong><span>Reading local records</span></div> : dashboard && transactions ? (transactions.total === 0 && page === 'overview' && !dashboardState.range.start_date && !dashboardState.range.end_date ? <EmptyLedger onDemo={() => void loadDemo()} onImport={() => setImporting(true)}/> : <>{(page === 'overview' || page === 'analytics') && <><DashboardControls dashboard={dashboardState}/>{!!dashboard.unresolved_credit_count && <section className="insight-note credit-review-notice" aria-label="Credits needing review"><div><strong>{dashboard.unresolved_credit_count} positive credit{dashboard.unresolved_credit_count === 1 ? '' : 's'} · {formatCents(dashboard.unresolved_credit_cents ?? 0)} needs review</strong><p>Separate from classified income, expenses, and net cash flow in the displayed range. Choose Income, Refund, or Transfer to classify each credit.</p></div><button className="button secondary" onClick={reviewCredits}>Review credits</button></section>}{!dashboard.recent_transactions.length && <p className="insight-note">No transactions in the displayed range. Clear the range to see your full ledger.</p>}</>} {page === 'overview' && <Overview data={dashboard} onNavigate={navigate}/>} {page === 'transactions' && <TransactionsPage key={transactionCategory + JSON.stringify(transactionFilters)} page={transactions} categories={categories} initialCategory={transactionCategory} initialFilters={transactionFilters} onRefresh={refreshTransactionSummary}/>} {page === 'analytics' && <AnalyticsPage data={dashboard}/>} {page === 'recurring' && <InsightsPage title="Recurring payments" eyebrow="Patterns worth noticing" description="Likely repeating charges based on timing, merchant, and amount similarity." recurring={recurring} onChanged={refreshInsights}/>} {page === 'alerts' && <InsightsPage title="Potential duplicates" eyebrow="A second look" description="Highly similar charges close together in time, ready for your review." duplicates={duplicates} onChanged={refreshInsights}/>} {page === 'settings' && <SettingsPage categories={categories} rules={merchantRules} onCreateCategory={createCategory} onCreateRule={createMerchantRule} onUpdateRule={updateMerchantRule} onDeleteRule={deleteMerchantRule} onReviewOther={reviewOther} onExport={api.exportTransactions} onDeleteAll={deleteAll}/>}</>) : <div className="loading-state error"><AlertTriangle size={28}/><strong>Ledger couldn’t open</strong><span>Start the FastAPI service at 127.0.0.1:8000, then try again.</span><button className="button secondary" onClick={() => void refresh()}>Try again</button></div>}</div>
    </main>{importing && <CsvImportModal onClose={() => setImporting(false)} onImported={result => { setImporting(false); setNotice({ tone: 'success', message: result.already_processed ? `This file was already imported; Ledger added no duplicate rows.` : `${result.imported_count} ${result.imported_count === 1 ? 'transaction' : 'transactions'} imported into your local ledger.` }); void refresh() }}/>}</div>
}
