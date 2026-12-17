import { type FormEvent, useState } from 'react'
import { X } from 'lucide-react'

import { api } from '../lib/api'
import { useDialog } from '../lib/useDialog'
import type { Transaction } from '../types'

export function TransactionEditor({ transaction, categories, onClose, onSaved }: { transaction: Transaction | null; categories: string[]; onClose: () => void; onSaved: () => void }) {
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
  return <div className="modal-backdrop" role="presentation"><div ref={dialog} className="modal" role="dialog" aria-modal="true" aria-label={transaction ? 'Edit transaction' : 'Add transaction'}><div className="modal-heading"><div><h2>{transaction ? 'Edit transaction' : 'Add transaction'}</h2></div><button className="icon-button" disabled={saving} onClick={onClose} aria-label="Close"><X size={19}/></button></div><form className="form-grid" onSubmit={submit}><label className="full">Description<input name="description" required defaultValue={transaction?.description}/></label><label>Date<input name="date" type="date" required defaultValue={transaction?.date ?? new Date().toISOString().slice(0, 10)}/></label><label>Amount in dollars<input name="amount" type="number" step="0.01" required defaultValue={transaction ? transaction.amount_cents / 100 : ''} placeholder="-24.50"/></label><label>Category<select name="category" defaultValue={transaction?.category ?? ''}>{!transaction && <option value="" aria-label="Automatic — use merchant rules">Automatic: use merchant rules</option>}{categories.map(item => <option key={item}>{item}</option>)}</select></label><label>Type<select name="kind" defaultValue={transaction?.needs_review ? '' : transaction?.kind ?? ''}>{transaction?.needs_review && <option value="" aria-label="Needs review — keep unresolved">Needs review: keep unresolved</option>}{!transaction && <option value="" aria-label="Automatic — infer from description and amount">Automatic: infer from description and amount</option>}<option value="expense">Expense</option><option value="income">Income</option><option value="refund">Refund</option><option value="transfer">Transfer</option></select></label>{transaction?.needs_review && <p className="insight-note full">Positive credit needs review. Choose Income, Refund, or Transfer when known. Saving other fields keeps it unresolved. Older positive expense records are included without changing their stored type.</p>}<label className="full">Account<input name="account" defaultValue={transaction?.account ?? ''} placeholder="Checking"/></label><label className="full">Notes<textarea name="notes" defaultValue={transaction?.notes ?? ''} rows={3}/></label>{error && <p className="form-error full">{error}</p>}<div className="modal-actions full"><button type="button" className="button secondary" disabled={saving} onClick={onClose}>Cancel</button><button className="button primary" disabled={saving}>{saving ? 'Saving…' : 'Save transaction'}</button></div></form></div></div>
}
