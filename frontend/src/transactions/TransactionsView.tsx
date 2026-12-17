import { type ComponentType, type FormEvent, useState } from 'react'
import { ChevronLeft, ChevronRight, Plus, Search } from 'lucide-react'

import { TransactionRow } from './TransactionRow'
import { defaultQuery, useTransactions, type FetchTransactions, type TransactionQuery } from './useTransactions'
import type { Transaction, TransactionPage } from '../types'

type EditorProps = {
  transaction: Transaction | null
  categories: string[]
  onClose: () => void
  onSaved: () => void
}

export type TransactionsPageProps = {
  page: TransactionPage
  categories: string[]
  initialCategory?: string
  initialFilters?: Partial<TransactionQuery>
  onRefresh?: () => Promise<void>
}

export function TransactionsView({ page: initialPage, categories, initialCategory = '', initialFilters = {},
  onRefresh, fetchTransactions, Editor }: TransactionsPageProps & {
  fetchTransactions: FetchTransactions
  Editor?: ComponentType<EditorProps>
}) {
  const { data: page, query, pending, error, load, retry } = useTransactions(fetchTransactions, initialPage, initialCategory, initialFilters)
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
    void onRefresh?.()
  }
  return <div className="page-stack">
    <header className="page-heading compact"><div><h1>Transactions</h1><p>{page.total} matching records / {query.sort === 'date_desc' ? 'Newest first' : query.sort === 'date_asc' ? 'Oldest first' : query.sort === 'amount_desc' ? 'Highest signed amount first' : 'Lowest signed amount first'}</p></div>{Editor && <button className="button primary" onClick={() => setAdding(true)}><Plus size={17}/> Add transaction</button>}</header>
    <form className="filter-bar transaction-filters" onSubmit={apply}>
      <label className="search-field"><span>Search transactions</span><input value={draft.search} onChange={e => setDraft({ ...draft, search: e.target.value })} placeholder="Search merchant or description" aria-label="Search transactions" /></label>
      <label>Category filter<select value={draft.category} onChange={e => setDraft({ ...draft, category: e.target.value })} aria-label="Filter by category"><option value="">All categories</option>{categories.map(item => <option key={item}>{item}</option>)}</select></label>
      <label>Credit review<select value={draft.needs_review} onChange={e => setDraft({ ...draft, needs_review: e.target.value })}><option value="">All transactions</option><option value="true">Needs review (positive credits)</option></select></label>
      <label>Start date<input type="date" value={draft.start_date} onChange={e => setDraft({ ...draft, start_date: e.target.value })}/></label>
      <label>End date<input type="date" value={draft.end_date} onChange={e => setDraft({ ...draft, end_date: e.target.value })}/></label>
      <label>Sort transactions<select value={draft.sort} onChange={e => {
        const sort = e.target.value
        setDraft({ ...draft, sort }); void load({ ...query, sort, page: 1 })
      }}><option value="date_desc">Newest first</option><option value="date_asc">Oldest first</option><option value="amount_desc">Highest signed amount first</option><option value="amount_asc">Lowest signed amount first</option></select></label>
      <button className="button secondary" type="submit">Apply filters</button><button className="button secondary" type="button" onClick={clear}>Clear filters</button>
      <p className="filter-help">Dates include both endpoints. Signed amounts: positive money in sorts above negative money out.</p>
    </form>
    <p className="filter-help" aria-label="Applied transaction filters">Applied: {query.search ? `search “${query.search}”` : 'all merchants'} / {query.category || 'all categories'} / {query.needs_review ? 'Needs review credits' : 'all review states'} / {query.start_date || 'any start date'} through {query.end_date || 'any end date'}</p>
    {rangeError && <p className="form-error" role="alert">{rangeError}</p>}
    {error && <div className="form-error" role="alert">{error} <button className="text-button" onClick={() => void retry()}>Retry transactions</button></div>}
    {pending && <p role="status">Loading transactions… Previous results remain visible until the request succeeds.</p>}
    <section className="panel transaction-panel" aria-label="Transaction results" aria-busy={pending}><div className="transaction-header"><span>Merchant / account</span><span>Category</span><span>Amount / type</span><span /></div>{page.items.length ? page.items.map(item => <TransactionRow key={item.id} transaction={item} onEdit={pending || !Editor ? undefined : setEditing} />) : <div className="mini-empty"><Search size={24}/><strong>{query.search || query.category || query.needs_review || query.start_date || query.end_date ? 'No matching transactions' : 'No transactions yet'}</strong><span>{query.search || query.category || query.needs_review || query.start_date || query.end_date ? 'Clear or change your filters to find other records.' : Editor ? 'Import a CSV or add your first transaction.' : 'The fictional ledger has no records in this range.'}</span></div>}<div className="pagination"><span>Page {page.page} of {page.pages} · {page.total} matching records</span><div><button className="icon-button" aria-label="Previous page" disabled={pending || page.page <= 1} onClick={() => void load({ ...query, page: page.page - 1 })}><ChevronLeft size={17}/></button><button className="icon-button" aria-label="Next page" disabled={pending || page.page >= page.pages} onClick={() => void load({ ...query, page: page.page + 1 })}><ChevronRight size={17}/></button></div></div></section>
    {Editor && (adding || editing) && <Editor transaction={editing} categories={categories} onClose={() => { setAdding(false); setEditing(null) }} onSaved={saved} />}
  </div>
}
