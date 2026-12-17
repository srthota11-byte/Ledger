import { useEffect, useState } from 'react'
import { BookOpen, LayoutDashboard, Menu, MessageSquareText, Moon, Sun, WalletCards, X } from 'lucide-react'

import { AskAIPage } from '../ask-ai/AskAIPage'
import { DashboardControls } from '../dashboard/DashboardControls'
import { Overview } from '../dashboard/Overview'
import { useDashboard } from '../dashboard/useDashboard'
import { useDialog } from '../lib/useDialog'
import { TransactionsView } from '../transactions/TransactionsView'
import type { TransactionPage } from '../types'
import { demo, demoCategories } from './adapter'
import { demoMonths } from './fixture'
import './demo.css'

const pages = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'transactions', label: 'Transactions', icon: WalletCards },
  { id: 'ask-ai', label: 'Ask AI', icon: MessageSquareText },
  { id: 'about', label: 'How it works', icon: BookOpen },
] as const
type Page = (typeof pages)[number]['id']

function ModelExamples() {
  return <section className="panel ask-panel demo-examples" aria-labelledby="model-examples">
    <h2 id="model-examples">Local model examples</h2>
    <p>These scripted examples show how routing works in the local app. The hosted demo calculates presets in your browser.</p>
    <details>
      <summary>Show spending by category from 2026-10-01 to 2026-10-31</summary>
      <p><strong>Example response</strong></p>
      <p>The local router selects spending by category. Ledger validates the date range and calculates the category table from SQLite. Select Spending by category in the preset above to calculate it from this demo’s records.</p>
    </details>
    <details>
      <summary>Show spending from November 1 or November 8 through November 30, 2026</summary>
      <p><strong>Example response</strong></p>
      <p>Which start date should I use, November 1 or November 8? Choose one start date and one end date in the spending preset.</p>
    </details>
  </section>
}

function HowItWorks() {
  return <div className="page-stack">
    <header className="page-heading"><div><h1>How it works</h1><p>Ledger’s local architecture and the experiment behind Ask AI.</p></div></header>
    <section className="panel ask-panel">
      <h2>Local data, exact totals</h2>
      <p>The React interface calls a loopback FastAPI service. The service previews and validates CSV imports before storing transactions in SQLite as signed integer cents. Dashboard and spending queries calculate the totals from those records.</p>
      <h2>Model routing</h2>
      <p>For a free-text question, the local API sends the question, routing instructions, and a schema to Ollama. The model selects a supported route. The API validates the route and explicit dates, then calculates figures from SQLite. Ledger sends no transaction rows or balances to the model.</p>
      <h2>Experimental LoRA evaluation</h2>
      <p>An experimental Qwen2.5-1.5B-Instruct LoRA answered 39 of 48 held-out fictional prompts correctly end to end under matched unconstrained greedy decoding. The adapter failed the promotion gate because two ambiguous start-only questions produced spending results. The browser demo runs presets over bundled fictional records.</p>
      <a href="https://github.com/srthota11-byte/Ledger/blob/d6e771b4806b7fa6ac76b9222060b7510e417635/docs/ASK-AI-ROUTER-LORA-RESULTS.md">Read the LoRA evaluation</a>
    </section>
  </div>
}

export function DemoApp() {
  const [page, setPage] = useState<Page>('overview')
  const [dark, setDark] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const menu = useDialog<HTMLElement>(menuOpen, () => setMenuOpen(false))
  const dashboard = useDashboard(demo.dashboard)
  const { refreshApplied } = dashboard
  const [transactions, setTransactions] = useState<TransactionPage | null>(null)

  useEffect(() => {
    void refreshApplied()
    void demo.transactions().then(setTransactions)
  }, [refreshApplied])

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  }, [dark])

  function navigate(target: Page) {
    setPage(target)
    setMenuOpen(false)
    window.scrollTo(0, 0)
  }

  return <div className="app-shell demo-shell">
    <aside ref={menu} role={menuOpen ? 'dialog' : undefined} aria-modal={menuOpen || undefined}
      aria-label={menuOpen ? 'Navigation menu' : undefined} className={`sidebar ${menuOpen ? 'open' : ''}`}>
      <div className="brand">
        <div className="brand-mark" aria-hidden="true"><span>L</span></div><div><strong>Ledger</strong><small>Private finance</small></div>
        <button className="icon-button close-mobile" onClick={() => setMenuOpen(false)} aria-label="Close menu"><X size={18}/></button>
      </div>
      <nav aria-label="Primary navigation">{pages.map(({ id, label, icon: Icon }) =>
        <button key={id} className={page === id ? 'active' : ''} aria-current={page === id ? 'page' : undefined} onClick={() => navigate(id)}>
          <Icon size={18}/><span>{label}</span>
        </button>)}</nav>
      <div className="sidebar-foot"><div className="local-badge"><div><strong>Demo mode</strong><small>Read-only workspace</small></div></div></div>
    </aside>
    {menuOpen && <button className="mobile-scrim" onClick={() => setMenuOpen(false)} aria-label="Close navigation"/>}
    <main className="main">
      <header className="topbar">
        <div className="topbar-left"><button className="icon-button menu-button" onClick={() => setMenuOpen(true)} aria-label="Open menu"><Menu size={20}/></button>
          <div><span>Demo mode</span><strong>{pages.find(item => item.id === page)?.label}</strong></div>
        </div>
        <div className="topbar-actions"><span className="fictional-label">Fictional data</span>
          <button className="icon-button theme-toggle" onClick={() => setDark(!dark)} aria-label={dark ? 'Use light theme' : 'Use dark theme'}>
            {dark ? <Sun size={18}/> : <Moon size={18}/>}
          </button>
        </div>
      </header>
      <div className="page-content">
        {page === 'overview' && <>
          <DashboardControls dashboard={dashboard}/>
          {dashboard.data && <Overview data={dashboard.data} onViewTransactions={() => navigate('transactions')}>
            <div className="demo-next">
              <p>Explore two complete months of fictional spending, October and November 2026.</p>
              <button className="button secondary" onClick={() => navigate('transactions')}>Inspect transactions</button>
            </div>
            {!dashboard.data.recent_transactions.length && <p className="insight-note">No transactions in the displayed range. Clear the range to see the fictional ledger.</p>}
            {!!dashboard.data.unresolved_credit_count && <p className="insight-note">
              {dashboard.data.unresolved_credit_count} credit awaiting classification. Use the Credit review filter in Transactions to inspect it.
            </p>}
          </Overview>}
        </>}
        {page === 'transactions' && transactions && <div className="page-stack">
          <div className="demo-next">
            <p>Filter by merchant, category, or date, then compare spending across both months.</p>
            <button className="button secondary" onClick={() => navigate('ask-ai')}>Compare periods</button>
          </div>
          <TransactionsView page={transactions} categories={demoCategories} fetchTransactions={demo.transactions}/>
        </div>}
        {page === 'ask-ai' && <div className="page-stack">
          <AskAIPage askPreset={demo.askPreset} comparison={demoMonths}/>
          <ModelExamples/>
        </div>}
        {page === 'about' && <HowItWorks/>}
      </div>
    </main>
  </div>
}
