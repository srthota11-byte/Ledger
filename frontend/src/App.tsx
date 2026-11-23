import { FormEvent, useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle, ArrowDownRight, ArrowRight, ArrowUpRight, BarChart3, CalendarClock,
  CheckCircle2, ChevronLeft, ChevronRight, CircleDollarSign, Download, FileUp, LayoutDashboard,
  Menu, Moon, MoreHorizontal, Plus, RefreshCw, Search, Settings, ShieldCheck, Sparkles,
  Sun, Trash2, TrendingUp, Upload, WalletCards, X,
} from 'lucide-react'
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { api } from './lib/api'
import { formatCents } from './lib/money'
import type { Dashboard, Duplicate, ImportPreview, Recurring, Transaction, TransactionPage } from './types'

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
    </div>
    <span className={`category-chip ${categoryTone(transaction.category)}`}>{transaction.category}</span>
    <strong className={transaction.amount_cents > 0 ? 'money positive' : 'money'}>{formatCents(transaction.amount_cents)}</strong>
    {onEdit && <button className="icon-button subtle" aria-label={`Edit ${transaction.description}`} onClick={() => onEdit(transaction)}><MoreHorizontal size={18} /></button>}
  </div>
}

function Overview({ data, onNavigate }: { data: Dashboard; onNavigate: (page: PageName) => void }) {
  const chartData = data.monthly_spending.map(item => ({ ...item, label: monthLabel(item.month), amount: item.amount_cents / 100 }))
  return <div className="page-stack">
    <header className="page-heading"><div><p className="eyebrow">Financial snapshot</p><h1>Good evening.</h1><p>Here’s the shape of your money right now.</p></div><div className="period-pill">Last 90 days <ChevronRight size={15} /></div></header>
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
  </div>
}

function TransactionsPage({ page, categories, onRefresh }: { page: TransactionPage; categories: string[]; onRefresh: (query?: string) => Promise<void> }) {
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [editing, setEditing] = useState<Transaction | null>(null)
  const [adding, setAdding] = useState(false)
  const apply = (event: FormEvent) => { event.preventDefault(); void onRefresh(new URLSearchParams({ ...(search && { search }), ...(category && { category }) }).toString()) }
  return <div className="page-stack">
    <header className="page-heading compact"><div><p className="eyebrow">Every detail, searchable</p><h1>Transactions</h1><p>{page.total} records in your local ledger.</p></div><button className="button primary" onClick={() => setAdding(true)}><Plus size={17}/> Add transaction</button></header>
    <form className="filter-bar" onSubmit={apply}><label className="search-field"><Search size={17}/><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search merchant or description" aria-label="Search transactions" /></label><select value={category} onChange={e => setCategory(e.target.value)} aria-label="Filter by category"><option value="">All categories</option>{categories.map(item => <option key={item}>{item}</option>)}</select><button className="button secondary" type="submit">Apply filters</button></form>
    <section className="panel transaction-panel"><div className="transaction-header"><span>Merchant</span><span>Category</span><span>Amount</span><span /></div>{page.items.length ? page.items.map(item => <TransactionRow key={item.id} transaction={item} onEdit={setEditing} />) : <div className="mini-empty"><Search size={24}/><strong>No matching transactions</strong><span>Try clearing one of your filters.</span></div>}<div className="pagination"><span>Page {page.page} of {page.pages}</span><div><button className="icon-button" disabled={page.page === 1}><ChevronLeft size={17}/></button><button className="icon-button" disabled={page.page === page.pages}><ChevronRight size={17}/></button></div></div></section>
    {(adding || editing) && <TransactionEditor transaction={editing} categories={categories} onClose={() => { setAdding(false); setEditing(null) }} onSaved={() => { setAdding(false); setEditing(null); void onRefresh() }} />}
  </div>
}

function TransactionEditor({ transaction, categories, onClose, onSaved }: { transaction: Transaction | null; categories: string[]; onClose: () => void; onSaved: () => void }) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setSaving(true); setError('')
    const values = Object.fromEntries(new FormData(event.currentTarget))
    const { amount, ...fields } = values
    const payload = { ...fields, amount_cents: Math.round(Number(amount) * 100) }
    try { if (transaction) await api.updateTransaction(transaction.id, payload); else await api.createTransaction(payload); onSaved() } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not save') } finally { setSaving(false) }
  }
  return <div className="modal-backdrop" role="presentation"><div className="modal" role="dialog" aria-modal="true" aria-label={transaction ? 'Edit transaction' : 'Add transaction'}><div className="modal-heading"><div><p className="eyebrow">{transaction ? 'Update record' : 'Manual entry'}</p><h2>{transaction ? 'Edit transaction' : 'Add transaction'}</h2></div><button className="icon-button" onClick={onClose} aria-label="Close"><X size={19}/></button></div><form className="form-grid" onSubmit={submit}><label className="full">Description<input name="description" required defaultValue={transaction?.description}/></label><label>Date<input name="date" type="date" required defaultValue={transaction?.date ?? new Date().toISOString().slice(0, 10)}/></label><label>Amount in dollars<input name="amount" type="number" step="0.01" required defaultValue={transaction ? transaction.amount_cents / 100 : ''} placeholder="-24.50"/></label><label>Category<select name="category" defaultValue={transaction?.category ?? 'Other'}>{categories.map(item => <option key={item}>{item}</option>)}</select></label><label>Type<select name="kind" defaultValue={transaction?.kind ?? 'expense'}><option value="expense">Expense</option><option value="income">Income</option><option value="refund">Refund</option><option value="transfer">Transfer</option></select></label><label className="full">Account<input name="account" defaultValue={transaction?.account ?? ''} placeholder="Checking"/></label><label className="full">Notes<textarea name="notes" defaultValue={transaction?.notes ?? ''} rows={3}/></label>{error && <p className="form-error full">{error}</p>}<div className="modal-actions full"><button type="button" className="button secondary" onClick={onClose}>Cancel</button><button className="button primary" disabled={saving}>{saving ? 'Saving…' : 'Save transaction'}</button></div></form></div></div>
}

function InsightsPage({ title, eyebrow, description, recurring, duplicates }: { title: string; eyebrow: string; description: string; recurring?: Recurring[]; duplicates?: Duplicate[] }) {
  const isRecurring = Boolean(recurring)
  const items = recurring ?? duplicates ?? []
  return <div className="page-stack"><header className="page-heading"><div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1><p>{description}</p></div></header><div className="insight-note"><ShieldCheck size={18}/><span>{isRecurring ? 'These are pattern-based suggestions, not confirmed subscriptions.' : 'These are review prompts, not fraud determinations.'}</span></div><section className="insight-grid">{items.length ? items.map((raw, index) => {
    if (isRecurring) { const item = raw as Recurring; return <article className="insight-card" key={`${item.merchant}-${index}`}><div className="insight-icon"><RefreshCw size={20}/></div><span className={`confidence ${item.confidence}`}>{item.confidence} confidence</span><h3>{item.merchant}</h3><strong>{formatCents(item.typical_amount_cents)}</strong><p>{item.frequency} · next around {dateLabel(item.next_expected)}</p><div className="evidence">{item.evidence}</div><button className="button secondary">Review pattern</button></article> }
    const item = raw as Duplicate; return <article className="insight-card" key={item.transaction_ids.join('-')}><div className="insight-icon warn"><AlertTriangle size={20}/></div><span className={`confidence ${item.confidence}`}>{item.confidence} similarity</span><h3>{item.merchant}</h3><strong>{formatCents(item.amount_cents)}</strong><p>{dateLabel(item.dates[0])} · two records</p><div className="evidence">{item.evidence}</div><button className="button secondary">Compare records</button></article>
  }) : <div className="mini-empty wide"><CheckCircle2 size={28}/><strong>No suggestions to review</strong><span>Ledger will surface patterns after it has enough transaction history.</span></div>}</section></div>
}

function AnalyticsPage({ data }: { data: Dashboard }) {
  return <div className="page-stack"><header className="page-heading"><div><p className="eyebrow">Patterns, not predictions</p><h1>Analytics</h1><p>A clear breakdown calculated only from your stored records.</p></div></header><section className="analytics-list panel"><div className="panel-heading"><div><p className="eyebrow">Category detail</p><h3>Spending distribution</h3></div></div>{data.spending_by_category.map((item, index) => { const max = data.spending_by_category[0]?.amount_cents || 1; return <div className="analytics-row" key={item.category}><span className="rank">{String(index + 1).padStart(2, '0')}</span><div><strong>{item.category}</strong><span className="progress"><i style={{ width: `${(item.amount_cents / max) * 100}%`, background: COLORS[index % COLORS.length] }}/></span></div><strong>{formatCents(item.amount_cents)}</strong></div>})}</section></div>
}

function SettingsPage({ onDelete }: { onDelete: () => Promise<void> }) {
  return <div className="page-stack"><header className="page-heading"><div><p className="eyebrow">Local by design</p><h1>Settings</h1><p>Understand and control exactly where your financial data lives.</p></div></header><section className="settings-grid"><article className="panel setting-card"><div className="setting-icon"><ShieldCheck size={22}/></div><h3>Privacy boundary</h3><p>Ledger sends no transaction data to outside services. The API listens on your computer only.</p><span className="status-pill"><i/> Local storage active</span></article><article className="panel setting-card"><div className="setting-icon"><Download size={22}/></div><h3>Data ownership</h3><p>Your SQLite database lives in the backend data folder. Back it up like any other personal file.</p><button className="button secondary" disabled>Export coming next</button></article><article className="panel setting-card danger"><div className="setting-icon"><Trash2 size={22}/></div><h3>Delete financial data</h3><p>Remove all transactions, import history, and merchant rules from this local database.</p><button className="button danger-button" onClick={() => void onDelete()}><Trash2 size={16}/> Delete all data</button></article></section><div className="hosting-warning"><AlertTriangle size={18}/><p><strong>Not configured for public hosting.</strong> This MVP has no user authentication or at-rest encryption. Keep the service bound to localhost.</p></div></div>
}

function ImportModal({ onClose, onImported }: { onClose: () => void; onImported: () => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [columns, setColumns] = useState<string[]>([])
  const [mapping, setMapping] = useState({ date: '', description: '', amount: '', account: '' })
  const [positiveIs, setPositiveIs] = useState('debit')
  const [preview, setPreview] = useState<ImportPreview | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const chooseFile = async (selected: File | null) => {
    setFile(selected); setPreview(null); setError('')
    if (!selected) return
    const header = (await selected.slice(0, 4096).text()).split(/\r?\n/)[0]
    const found = header.split(',').map(value => value.replace(/^"|"$/g, '').trim())
    setColumns(found)
    const find = (words: string[]) => found.find(col => words.some(word => col.toLowerCase().includes(word))) ?? ''
    setMapping({ date: find(['date', 'posted']), description: find(['description', 'details', 'merchant']), amount: find(['amount']), account: find(['account']) })
  }
  const formData = (commit = false) => {
    const data = new FormData(); data.append('file', file!); data.append('mapping', JSON.stringify({ ...mapping, account: mapping.account || null })); data.append('positive_is', positiveIs); if (commit) data.append('idempotency_key', `${file!.name}-${file!.size}-${file!.lastModified}`); return data
  }
  const runPreview = async () => { if (!file) return; setBusy(true); setError(''); try { setPreview(await api.previewImport(formData())) } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not preview') } finally { setBusy(false) } }
  const commit = async () => { if (!file) return; setBusy(true); setError(''); try { await api.commitImport(formData(true)); onImported() } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not import') } finally { setBusy(false) } }
  return <div className="modal-backdrop"><div className="modal import-modal" role="dialog" aria-modal="true" aria-label="Import transactions"><div className="modal-heading"><div><p className="eyebrow">Explicit, reviewable import</p><h2>Import a bank CSV</h2></div><button className="icon-button" onClick={onClose} aria-label="Close"><X size={19}/></button></div>{!file ? <label className="drop-zone"><input type="file" accept=".csv,text/csv" onChange={event => void chooseFile(event.target.files?.[0] ?? null)}/><FileUp size={30}/><strong>Choose a CSV export</strong><span>Maximum 5 MiB · nothing is saved before review</span></label> : <><div className="selected-file"><FileUp size={20}/><div><strong>{file.name}</strong><span>{Math.ceil(file.size / 1024)} KB</span></div><button className="text-button" onClick={() => void chooseFile(null)}>Change</button></div><div className="mapping-grid"><label>Date column<select value={mapping.date} onChange={e => setMapping({ ...mapping, date: e.target.value })}><option value="">Select…</option>{columns.map(col => <option key={col}>{col}</option>)}</select></label><label>Description column<select value={mapping.description} onChange={e => setMapping({ ...mapping, description: e.target.value })}><option value="">Select…</option>{columns.map(col => <option key={col}>{col}</option>)}</select></label><label>Amount column<select value={mapping.amount} onChange={e => setMapping({ ...mapping, amount: e.target.value })}><option value="">Select…</option>{columns.map(col => <option key={col}>{col}</option>)}</select></label><label>Account column <span>optional</span><select value={mapping.account} onChange={e => setMapping({ ...mapping, account: e.target.value })}><option value="">None</option>{columns.map(col => <option key={col}>{col}</option>)}</select></label><label className="full">In this file, positive amounts represent<select value={positiveIs} onChange={e => setPositiveIs(e.target.value)}><option value="debit">Money spent (debits)</option><option value="credit">Money received (credits)</option></select></label></div>{preview && <div className="preview-box"><div><strong>{preview.rows.length} valid rows</strong><span>{preview.errors.length ? `${preview.errors.length} rows need correction` : 'Ready to import'}</span></div>{preview.rows.slice(0, 3).map(row => <div className="preview-row" key={row.row_number}><span>{row.date}</span><strong>{row.description}</strong><span>{formatCents(row.amount_cents)}</span></div>)}</div>}</>}{error && <p className="form-error">{error}</p>}<div className="modal-actions"><button className="button secondary" onClick={onClose}>Cancel</button>{file && (!preview ? <button className="button primary" disabled={busy || !mapping.date || !mapping.description || !mapping.amount} onClick={() => void runPreview()}>{busy ? 'Reading…' : 'Preview import'}</button> : <button className="button primary" disabled={busy || preview.errors.length > 0} onClick={() => void commit()}>{busy ? 'Importing…' : `Import ${preview.rows.length} rows`}</button>)}</div></div></div>
}

export default function App() {
  const [page, setPage] = useState<PageName>('overview')
  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [transactions, setTransactions] = useState<TransactionPage | null>(null)
  const [categories, setCategories] = useState<string[]>([])
  const [recurring, setRecurring] = useState<Recurring[]>([])
  const [duplicates, setDuplicates] = useState<Duplicate[]>([])
  const [loading, setLoading] = useState(true)
  const [notice, setNotice] = useState<Notice>(null)
  const [importing, setImporting] = useState(false)
  const [dark, setDark] = useState(savedThemeIsDark)
  const [mobileOpen, setMobileOpen] = useState(false)

  const refreshTransactions = useCallback(async (query = '') => setTransactions(await api.transactions(query)), [])
  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      const [dashboardData, transactionData, categoryData, recurringData, duplicateData] = await Promise.all([api.dashboard(), api.transactions(), api.categories(), api.recurring(), api.duplicates()])
      setDashboard(dashboardData); setTransactions(transactionData); setCategories(categoryData); setRecurring(recurringData); setDuplicates(duplicateData); setNotice(null)
    } catch (cause) { setNotice({ tone: 'error', message: cause instanceof Error ? `${cause.message} Is the local API running?` : 'Could not reach the local API.' }) } finally { setLoading(false) }
  }, [])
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
  const deleteAll = async () => { if (!window.confirm('Delete every local transaction and import record? This cannot be undone.')) return; await api.deleteAll(); setNotice({ tone: 'success', message: 'All local financial data was deleted.' }); await refresh(); setPage('overview') }
  const navigate = (target: PageName) => { setPage(target); setMobileOpen(false) }

  return <div className="app-shell">
    <aside className={`sidebar ${mobileOpen ? 'open' : ''}`}><div className="brand"><div className="brand-mark"><span>L</span></div><div><strong>Ledger</strong><small>Private finance</small></div><button className="icon-button close-mobile" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X size={18}/></button></div><nav aria-label="Primary navigation">{NAV_ITEMS.map(item => <button key={item.id} className={page === item.id ? 'active' : ''} onClick={() => navigate(item.id)}><item.icon size={18}/><span>{item.label}</span>{item.id === 'alerts' && duplicates.length > 0 && <b>{duplicates.length}</b>}</button>)}</nav><div className="sidebar-foot"><div className="local-badge"><span className="pulse"/><div><strong>Local mode</strong><small>Data stays here</small></div></div><p>Ledger MVP · v0.1</p></div></aside>{mobileOpen && <button className="mobile-scrim" onClick={() => setMobileOpen(false)} aria-label="Close navigation"/>}
    <main className="main"><header className="topbar"><div className="topbar-left"><button className="icon-button menu-button" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu size={20}/></button><div><span>Workspace</span><strong>{activeLabel}</strong></div></div><div className="topbar-actions"><button className="icon-button theme-toggle" onClick={() => setDark(!dark)} aria-label={dark ? 'Use light theme' : 'Use dark theme'}>{dark ? <Sun size={18}/> : <Moon size={18}/>}</button><button className="button primary import-button" onClick={() => setImporting(true)}><Upload size={16}/><span>Import CSV</span></button><div className="avatar">ST</div></div></header>
      {notice && <div className={`notice ${notice.tone}`}><span>{notice.tone === 'success' ? <CheckCircle2 size={17}/> : <AlertTriangle size={17}/>} {notice.message}</span><button onClick={() => setNotice(null)} aria-label="Dismiss"><X size={15}/></button></div>}
      <div className="page-content">{loading ? <div className="loading-state"><CircleDollarSign size={28}/><strong>Opening your ledger…</strong><span>Reading local records</span></div> : dashboard && transactions ? (transactions.total === 0 && page === 'overview' ? <EmptyLedger onDemo={() => void loadDemo()} onImport={() => setImporting(true)}/> : <>{page === 'overview' && <Overview data={dashboard} onNavigate={navigate}/>} {page === 'transactions' && <TransactionsPage page={transactions} categories={categories} onRefresh={refreshTransactions}/>} {page === 'analytics' && <AnalyticsPage data={dashboard}/>} {page === 'recurring' && <InsightsPage title="Recurring payments" eyebrow="Patterns worth noticing" description="Likely repeating charges based on timing, merchant, and amount similarity." recurring={recurring}/>} {page === 'alerts' && <InsightsPage title="Potential duplicates" eyebrow="A second look" description="Highly similar charges close together in time, ready for your review." duplicates={duplicates}/>} {page === 'settings' && <SettingsPage onDelete={deleteAll}/>}</>) : <div className="loading-state error"><AlertTriangle size={28}/><strong>Ledger couldn’t open</strong><span>Start the FastAPI service at 127.0.0.1:8000, then try again.</span><button className="button secondary" onClick={() => void refresh()}>Try again</button></div>}</div>
    </main>{importing && <ImportModal onClose={() => setImporting(false)} onImported={() => { setImporting(false); setNotice({ tone: 'success', message: 'Transactions imported into your local ledger.' }); void refresh() }}/>}</div>
}
