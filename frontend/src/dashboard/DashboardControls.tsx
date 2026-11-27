import type { useDashboard } from './useDashboard'

export function DashboardControls({ dashboard, title = 'Overview' }: { dashboard: ReturnType<typeof useDashboard>; title?: string }) {
  const { draft, setDraft, range } = dashboard
  const label = !range.start_date && !range.end_date ? 'All time'
    : `${range.start_date || 'Beginning of ledger'} through ${range.end_date || 'Latest record'}`
  return <section className="dashboard-range" aria-label="Dashboard date range">
    <header className="dashboard-heading"><h1>{title}</h1><p className="displayed-range" aria-label="Displayed dashboard range">Displayed range: {label}</p></header>
    <form className="filter-bar dashboard-filters" onSubmit={event => { event.preventDefault(); dashboard.apply() }}>
      <label>Start date<input type="date" value={draft.start_date} onChange={event => setDraft({ ...draft, start_date: event.target.value })}/></label>
      <label>End date<input type="date" value={draft.end_date} onChange={event => setDraft({ ...draft, end_date: event.target.value })}/></label>
      <button className="button secondary" type="submit">Apply range</button>
      <button className="button secondary" type="button" onClick={dashboard.clear}>Clear range</button>
    </form>
    {dashboard.validation && <p className="form-error" role="alert">{dashboard.validation}</p>}
    {dashboard.error && <div className="form-error" role="alert">{dashboard.error} <button className="text-button" onClick={() => void dashboard.retry()}>Retry dashboard</button></div>}
    {dashboard.pending && <p role="status">Updating dashboard… The previous data and displayed range remain visible.</p>}
  </section>
}
