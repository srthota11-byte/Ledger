import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle, BarChart3, CalendarClock,
  CheckCircle2, CircleDollarSign, LayoutDashboard,
  Menu, MessageSquareText, Moon, Settings, ShieldCheck, Sparkles,
  Sun, Upload, WalletCards, X,
} from 'lucide-react'

import { AskAIPage } from './ask-ai/AskAIPage'
import { ImportModal as CsvImportModal } from './import/ImportModal'
import { DashboardControls } from './dashboard/DashboardControls'
import { Overview } from './dashboard/Overview'
import { useDashboard } from './dashboard/useDashboard'
import { InsightsPage } from './insights/InsightsPage'
import { api } from './lib/api'
import { formatCents } from './lib/money'
import { useDialog } from './lib/useDialog'
import { SettingsPage } from './settings/SettingsPage'
import { TransactionEditor } from './transactions/TransactionEditor'
import { TransactionsView, type TransactionsPageProps } from './transactions/TransactionsView'
import type { TransactionQuery } from './transactions/useTransactions'
import type { Dashboard, Duplicate, MerchantRule, Recurring, TransactionPage } from './types'

type PageName = 'overview' | 'transactions' | 'analytics' | 'recurring' | 'alerts' | 'settings' | 'ask-ai'
type Notice = { tone: 'success' | 'error'; message: string } | null

const COLORS = Array.from({ length: 6 }, (_, index) => `var(--chart-${index + 1})`)

function savedThemeIsDark() {
  try { return typeof window !== 'undefined' && window.localStorage.getItem('ledger-theme') === 'dark' } catch { return false }
}

const NAV_ITEMS: Array<{ id: PageName; label: string; icon: typeof LayoutDashboard }> = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'transactions', label: 'Transactions', icon: WalletCards },
  { id: 'analytics', label: 'Analytics', icon: BarChart3 },
  { id: 'recurring', label: 'Recurring', icon: CalendarClock },
  { id: 'alerts', label: 'Alerts', icon: AlertTriangle },
  { id: 'ask-ai', label: 'Ask AI', icon: MessageSquareText },
  { id: 'settings', label: 'Settings', icon: Settings },
]

function EmptyLedger({ onDemo, onImport }: { onDemo: () => void; onImport: () => void }) {
  return <section className="empty-ledger">
    <div className="empty-orbit"><WalletCards size={30} /><span /><span /></div>
    <h2>Make your money<br />make sense.</h2>
    <p>Import a bank CSV or explore Ledger with a clearly labeled fictional dataset. Everything stays on this computer.</p>
    <div className="empty-actions">
      <button className="button primary" onClick={onImport}><Upload size={17} /> Import transactions</button>
      <button className="button secondary" onClick={onDemo}><Sparkles size={17} /> Explore demo</button>
    </div>
    <div className="privacy-note"><ShieldCheck size={16} /><span>No bank login. No trackers. No cloud sync.</span></div>
  </section>
}

export function TransactionsPage(props: TransactionsPageProps) {
  return <TransactionsView {...props} fetchTransactions={api.transactions} Editor={TransactionEditor}/>
}

function AnalyticsPage({ data }: { data: Dashboard }) {
  return <div className="page-stack"><section className="analytics-list panel"><div className="panel-heading"><div><h3>Spending distribution</h3></div></div>{data.spending_by_category.map((item, index) => { const max = data.spending_by_category[0]?.amount_cents || 1; return <div className="analytics-row" key={item.category}><span className="rank">{String(index + 1).padStart(2, '0')}</span><div><strong>{item.category}</strong><span className="progress"><i style={{ width: `${(item.amount_cents / max) * 100}%`, background: COLORS[index % COLORS.length] }}/></span></div><strong>{formatCents(item.amount_cents)}</strong></div>})}</section></div>
}

export default function App() {
  const [page, setPage] = useState<PageName>('overview')
  const dashboardState = useDashboard(api.dashboard)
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
    <aside ref={mobileDialog} role={mobileOpen ? "dialog" : undefined} aria-modal={mobileOpen || undefined} aria-label={mobileOpen ? "Navigation menu" : undefined} className={`sidebar ${mobileOpen ? 'open' : ''}`}><div className="brand"><div className="brand-mark" aria-hidden="true"><span>L</span></div><div><strong>Ledger</strong><small>Private finance</small></div><button className="icon-button close-mobile" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X size={18}/></button></div><nav aria-label="Primary navigation">{NAV_ITEMS.map(item => <button key={item.id} className={page === item.id ? 'active' : ''} onClick={() => navigate(item.id)}><item.icon size={18}/><span>{item.label}</span>{item.id === 'alerts' && duplicates.length > 0 && <b>{duplicates.length}</b>}</button>)}</nav><div className="sidebar-foot"><div className="local-badge"><div><strong>Local mode</strong><small>Data stays here</small></div></div><p>Ledger MVP · v0.1</p></div></aside>{mobileOpen && <button className="mobile-scrim" onClick={() => setMobileOpen(false)} aria-label="Close navigation"/>}
    <main className="main"><header className="topbar"><div className="topbar-left"><button className="icon-button menu-button" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu size={20}/></button><div><span>Private workspace</span><strong>{activeLabel}</strong></div></div><div className="topbar-actions"><button className="icon-button theme-toggle" onClick={() => setDark(!dark)} aria-label={dark ? 'Use light theme' : 'Use dark theme'}>{dark ? <Sun size={18}/> : <Moon size={18}/>}</button><button className="button secondary import-button" aria-label="Import CSV" onClick={() => setImporting(true)}><Upload size={16}/><span>Import CSV</span></button><div className="avatar">ST</div></div></header>
      {notice && <div className={`notice ${notice.tone}`}><span>{notice.tone === 'success' ? <CheckCircle2 size={17}/> : <AlertTriangle size={17}/>} {notice.message}</span><button onClick={() => setNotice(null)} aria-label="Dismiss"><X size={15}/></button></div>}
      <div className="page-content">{page === "ask-ai" ? <AskAIPage askQuestion={api.askQuestion} askPreset={api.askPreset}/> : loading ? <div className="loading-state"><CircleDollarSign size={28}/><strong>Opening your ledger…</strong><span>Reading local records</span></div> : dashboard && transactions ? (transactions.total === 0 && page === 'overview' && !dashboardState.range.start_date && !dashboardState.range.end_date ? <EmptyLedger onDemo={() => void loadDemo()} onImport={() => setImporting(true)}/> : <>{(page === 'overview' || page === 'analytics') && <><DashboardControls dashboard={dashboardState} title={page === 'overview' ? 'Overview' : 'Analytics'}/>{page === 'analytics' && <>{!!dashboard.unresolved_credit_count && <section className="insight-note credit-review-notice" aria-label="Credits needing review"><div><strong>{dashboard.unresolved_credit_count} positive credit{dashboard.unresolved_credit_count === 1 ? '' : 's'} / {formatCents(dashboard.unresolved_credit_cents ?? 0)} needs review</strong><p>Separate from classified income, expenses, and net cash flow in the displayed range. Choose Income, Refund, or Transfer to classify each credit.</p></div><button className="button secondary" onClick={reviewCredits}>Review credits</button></section>}{!dashboard.recent_transactions.length && <p className="insight-note">No transactions in the displayed range. Clear the range to see your full ledger.</p>}</>}</>} {page === 'overview' && <Overview data={dashboard} onViewTransactions={() => navigate('transactions')}>{!!dashboard.unresolved_credit_count && <section className="insight-note credit-review-notice" aria-label="Credits needing review"><div><strong>{dashboard.unresolved_credit_count} positive credit{dashboard.unresolved_credit_count === 1 ? '' : 's'} / {formatCents(dashboard.unresolved_credit_cents ?? 0)} needs review</strong><p>Separate from classified income, expenses, and net cash flow in the displayed range. Choose Income, Refund, or Transfer to classify each credit.</p></div><button className="button secondary" onClick={reviewCredits}>Review credits</button></section>}{!dashboard.recent_transactions.length && <p className="insight-note">No transactions in the displayed range. Clear the range to see your full ledger.</p>}</Overview>} {page === 'transactions' && <TransactionsPage key={transactionCategory + JSON.stringify(transactionFilters)} page={transactions} categories={categories} initialCategory={transactionCategory} initialFilters={transactionFilters} onRefresh={refreshTransactionSummary}/>} {page === 'analytics' && <AnalyticsPage data={dashboard}/>} {page === 'recurring' && <InsightsPage title="Recurring payments" eyebrow="Patterns worth noticing" description="Likely repeating charges based on timing, merchant, and amount similarity." recurring={recurring} onChanged={refreshInsights}/>} {page === 'alerts' && <InsightsPage title="Potential duplicates" eyebrow="A second look" description="Highly similar charges close together in time, ready for your review." duplicates={duplicates} onChanged={refreshInsights}/>} {page === 'settings' && <SettingsPage categories={categories} rules={merchantRules} onCreateCategory={createCategory} onCreateRule={createMerchantRule} onUpdateRule={updateMerchantRule} onDeleteRule={deleteMerchantRule} onReviewOther={reviewOther} onExport={api.exportTransactions} onDeleteAll={deleteAll}/>}</>) : <div className="loading-state error"><AlertTriangle size={28}/><strong>Ledger couldn’t open</strong><span>Start the FastAPI service at 127.0.0.1:8000, then try again.</span><button className="button secondary" onClick={() => void refresh()}>Try again</button></div>}</div>
    </main>{importing && <CsvImportModal onClose={() => setImporting(false)} onImported={result => { setImporting(false); setNotice({ tone: 'success', message: result.already_processed ? `This file was already imported; Ledger added no duplicate rows.` : `${result.imported_count} ${result.imported_count === 1 ? 'transaction' : 'transactions'} imported into your local ledger.` }); void refresh() }}/>}</div>
}
