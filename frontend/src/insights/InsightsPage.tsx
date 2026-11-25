import { FormEvent, useState } from 'react'
import { AlertTriangle, CheckCircle2, RefreshCw, ShieldCheck, X } from 'lucide-react'

import { api } from '../lib/api'
import { formatCents } from '../lib/money'
import { useDialog } from '../lib/useDialog'
import type { Duplicate, DuplicateComparison, Recurring } from '../types'

function dateLabel(value: string) {
  return new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric' }).format(new Date(`${value}T12:00:00`))
}

type Props = {
  title: string
  eyebrow: string
  description: string
  recurring?: Recurring[]
  duplicates?: Duplicate[]
  onChanged: () => Promise<void>
}

const CADENCES = ['weekly', 'monthly', 'quarterly', 'annual']

export function InsightsPage({ title, eyebrow, description, recurring, duplicates, onChanged }: Props) {
  const isRecurring = Boolean(recurring)
  const activeItems = recurring ?? duplicates ?? []
  const [showDismissed, setShowDismissed] = useState(false)
  const [dismissedItems, setDismissedItems] = useState<Array<Recurring | Duplicate>>([])
  const [selectedRecurring, setSelectedRecurring] = useState<Recurring | null>(null)
  const [comparison, setComparison] = useState<DuplicateComparison | null>(null)
  const [loadingComparison, setLoadingComparison] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const dialog = useDialog(Boolean(selectedRecurring || comparison), () => {
    setSelectedRecurring(null); setComparison(null)
  }, busy)

  const displayed = showDismissed ? dismissedItems : activeItems

  const toggleDismissed = async () => {
    setError('')
    if (showDismissed) { setShowDismissed(false); return }
    try {
      const all = isRecurring ? await api.recurring(true) : await api.duplicates(true)
      setDismissedItems(all.filter(item => isRecurring
        ? (item as Recurring).review_status === 'dismissed'
        : (item as Duplicate).dismissed))
      setShowDismissed(true)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not load dismissed suggestions.') }
  }

  const refreshDismissed = async () => {
    if (!showDismissed) return
    const all = isRecurring ? await api.recurring(true) : await api.duplicates(true)
    setDismissedItems(all.filter(item => isRecurring
      ? (item as Recurring).review_status === 'dismissed'
      : (item as Duplicate).dismissed))
  }

  const openComparison = async (item: Duplicate) => {
    if (loadingComparison) return
    setLoadingComparison(true); setError('')
    try { setComparison(await api.compareDuplicate(item.transaction_ids)) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Those records are no longer available for comparison.'); await onChanged() }
    finally { setLoadingComparison(false) }
  }

  const mutateRecurring = async (payload: Parameters<typeof api.reviewRecurring>[0]) => {
    if (busy) return
    setBusy(true); setError('')
    try { await api.reviewRecurring(payload); await onChanged(); await refreshDismissed(); setSelectedRecurring(null) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not save this review.') }
    finally { setBusy(false) }
  }

  const saveOverrides = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!selectedRecurring) return
    const values = Object.fromEntries(new FormData(event.currentTarget))
    const cents = -Math.abs(Math.round(Number(values.amount) * 100))
    const cadence = String(values.cadence)
    const payload: Parameters<typeof api.reviewRecurring>[0] = {
      merchant: selectedRecurring.merchant,
      decision: 'reviewed',
    }
    if (cents !== selectedRecurring.detected_amount_cents) payload.expected_amount_cents = cents
    if (cadence !== selectedRecurring.detected_frequency) payload.cadence = cadence
    if (payload.expected_amount_cents === undefined && payload.cadence === undefined) {
      setError('Change the expected amount or cadence, or use Reset to detected.')
      return
    }
    void mutateRecurring(payload)
  }

  const resetRecurring = async (merchant: string) => {
    if (busy) return
    setBusy(true); setError('')
    try { await api.resetRecurring(merchant); await onChanged(); await refreshDismissed(); setSelectedRecurring(null) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not reset this review.') }
    finally { setBusy(false) }
  }

  const mutateDuplicate = async (restore: boolean) => {
    if (busy || !comparison) return
    setBusy(true); setError('')
    try {
      if (restore) await api.restoreDuplicate(comparison.transaction_ids)
      else await api.dismissDuplicate(comparison.transaction_ids)
      await onChanged(); await refreshDismissed(); setComparison(null)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'The records changed. Refresh and compare them again.'); await onChanged() }
    finally { setBusy(false) }
  }

  return <div className="page-stack">
    <header className="page-heading"><div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1><p>{description}</p></div><button className="button secondary" onClick={() => void toggleDismissed()}>{showDismissed ? 'Show active' : 'View dismissed'}</button></header>
    <div className="insight-note"><ShieldCheck size={18}/><span>{isRecurring ? 'Dates are estimates. Confirming a pattern records your judgment and does not change transactions.' : 'These are review prompts, not fraud determinations. Dismissing one never changes either transaction.'}</span></div>
    {error && <p className="form-error" role="alert">{error}</p>}
    <section className="insight-grid">{displayed.length ? displayed.map((raw, index) => {
      if (isRecurring) {
        const item = raw as Recurring
        return <article className="insight-card" key={`${item.merchant}-${index}`}><div className="insight-icon"><RefreshCw size={20}/></div><span className={`confidence ${item.confidence}`}>{item.confidence} confidence</span><h3>{item.merchant}</h3><strong>{formatCents(item.typical_amount_cents)}</strong><p>{item.frequency} · estimated next {dateLabel(item.next_expected)}</p>{(item.amount_overridden || item.cadence_overridden) && <span className="override-badge">User override</span>}{item.review_status === 'recurring' && <span className="override-badge confirmed">Confirmed by you</span>}<div className="evidence">{item.evidence}</div><button className="button secondary" onClick={() => setSelectedRecurring(item)}>{item.review_status === 'dismissed' ? 'Review dismissed pattern' : 'Review pattern'}</button></article>
      }
      const item = raw as Duplicate
      return <article className="insight-card" key={item.transaction_ids.join('-')}><div className="insight-icon warn"><AlertTriangle size={20}/></div><span className={`confidence ${item.confidence}`}>{item.confidence} similarity</span><h3>{item.merchant}</h3><strong>{formatCents(item.amount_cents)}</strong><p>{dateLabel(item.dates[0])} · two records</p><div className="evidence">{item.evidence}</div><button className="button secondary" aria-disabled={loadingComparison} aria-busy={loadingComparison} onClick={() => void openComparison(item)}>{loadingComparison ? 'Loading…' : 'Compare records'}</button></article>
    }) : <div className="mini-empty wide"><CheckCircle2 size={28}/><strong>{showDismissed ? 'No dismissed suggestions' : 'No suggestions to review'}</strong><span>{showDismissed ? 'Dismissed reviews will appear here.' : 'Ledger will surface patterns after it has enough transaction history.'}</span></div>}</section>

    {selectedRecurring && <div className="modal-backdrop" role="presentation"><div ref={dialog} className="modal insight-review-modal" role="dialog" aria-modal="true" aria-label="Review recurring pattern"><div className="modal-heading"><div><p className="eyebrow">Your judgment</p><h2>Review recurring pattern</h2></div><button className="icon-button" disabled={busy} onClick={() => setSelectedRecurring(null)} aria-label="Close"><X size={19}/></button></div><div className="review-summary"><div><span>Detected amount</span><strong>{formatCents(selectedRecurring.detected_amount_cents)}</strong></div><div><span>Detected cadence</span><strong>{selectedRecurring.detected_frequency}</strong></div><div><span>Last observed</span><strong>{dateLabel(selectedRecurring.last_observed)}</strong></div><div><span>Estimated next date</span><strong>{dateLabel(selectedRecurring.next_expected)}</strong></div></div><p className="estimate-note">The next date is an estimate based on the effective cadence.</p><div className="evidence"><strong>Evidence</strong><br/>{selectedRecurring.evidence}</div><form className="form-grid review-form" onSubmit={saveOverrides}><label>Expected amount in dollars<input name="amount" type="number" step="0.01" min="0.01" required defaultValue={Math.abs(selectedRecurring.typical_amount_cents / 100).toFixed(2)}/></label><label>Cadence<select name="cadence" defaultValue={selectedRecurring.frequency}>{CADENCES.map(item => <option key={item}>{item}</option>)}</select></label><div className="modal-actions full"><button type="button" className="button secondary" disabled={busy} onClick={() => void resetRecurring(selectedRecurring.merchant)}>Reset to detected</button><button type="button" className="button secondary" disabled={busy} onClick={() => void mutateRecurring({ merchant: selectedRecurring.merchant, decision: 'dismissed' })}>Dismiss</button><button type="button" className="button secondary" disabled={busy} onClick={() => void mutateRecurring({ merchant: selectedRecurring.merchant, decision: 'recurring' })}>Mark recurring</button><button className="button primary" disabled={busy}>{busy ? 'Saving…' : 'Save overrides'}</button></div></form>{error && <p className="form-error" role="alert">{error}</p>}</div></div>}

    {comparison && <div className="modal-backdrop" role="presentation"><div ref={dialog} className="modal insight-review-modal" role="dialog" aria-modal="true" aria-label="Compare potential duplicate"><div className="modal-heading"><div><p className="eyebrow">Current records</p><h2>Compare potential duplicate</h2></div><button className="icon-button" disabled={busy} onClick={() => setComparison(null)} aria-label="Close"><X size={19}/></button></div><div className="comparison-grid">{comparison.records.map(record => <article key={record.id}><span>Record #{record.id}</span><h3>{record.description}</h3><strong>{formatCents(record.amount_cents)}</strong><dl><dt>Date</dt><dd>{dateLabel(record.date)}</dd><dt>Account</dt><dd>{record.account ?? 'No account'}</dd></dl></article>)}</div><p className="estimate-note">Dismissal hides only this exact pair. It does not delete, merge, or recategorize either record.</p><div className="modal-actions"><button type="button" className="button secondary" disabled={busy} onClick={() => setComparison(null)}>Cancel</button><button className="button primary" disabled={busy} onClick={() => void mutateDuplicate(comparison.dismissed)}>{busy ? 'Saving…' : comparison.dismissed ? 'Restore alert' : 'Dismiss alert'}</button></div>{error && <p className="form-error" role="alert">{error}</p>}</div></div>}
  </div>
}
