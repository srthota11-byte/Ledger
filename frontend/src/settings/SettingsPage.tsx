import { FormEvent, useState } from 'react'
import { AlertTriangle, Download, Pencil, Plus, ShieldCheck, Tags, Trash2 } from 'lucide-react'

import type { MerchantRule } from '../types'

type RuleInput = { merchant: string; category: string }

export function SettingsPage({
  categories,
  rules,
  onCreateCategory,
  onCreateRule,
  onUpdateRule,
  onDeleteRule,
  onReviewOther,
  onExport,
  onDeleteAll,
}: {
  categories: string[]
  rules: MerchantRule[]
  onCreateCategory: (name: string) => Promise<void>
  onCreateRule: (input: RuleInput) => Promise<void>
  onUpdateRule: (id: number, input: RuleInput) => Promise<void>
  onDeleteRule: (id: number) => Promise<void>
  onReviewOther: () => void
  onExport: () => Promise<{ blob: Blob; filename: string }>
  onDeleteAll: () => Promise<void>
}) {
  const [categoryName, setCategoryName] = useState('')
  const [merchant, setMerchant] = useState('')
  const [ruleCategory, setRuleCategory] = useState(categories[0] ?? '')
  const [editing, setEditing] = useState<MerchantRule | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState('')
  const [exportComplete, setExportComplete] = useState(false)

  const effectiveRuleCategory = categories.includes(ruleCategory)
    ? ruleCategory
    : categories[0] ?? ''

  const createCategory = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true); setError('')
    try {
      await onCreateCategory(categoryName)
      setCategoryName('')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not create the category.')
    } finally { setBusy(false) }
  }

  const saveRule = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true); setError('')
    try {
      if (editing) await onUpdateRule(editing.id, { merchant, category: effectiveRuleCategory })
      else await onCreateRule({ merchant, category: effectiveRuleCategory })
      setEditing(null); setMerchant(''); setRuleCategory(categories[0] ?? '')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not save the merchant rule.')
    } finally { setBusy(false) }
  }

  const editRule = (rule: MerchantRule) => {
    setEditing(rule); setMerchant(rule.merchant); setRuleCategory(rule.category); setError('')
  }

  const deleteRule = async (rule: MerchantRule) => {
    if (!window.confirm(`Delete the rule for ${rule.merchant}? Existing transactions will not change.`)) return
    setBusy(true); setError('')
    try {
      await onDeleteRule(rule.id)
      if (editing?.id === rule.id) { setEditing(null); setMerchant('') }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not delete the merchant rule.')
    } finally { setBusy(false) }
  }

  const exportTransactions = async () => {
    if (exporting) return
    setExporting(true); setExportError(''); setExportComplete(false)
    try {
      const { blob, filename } = await onExport()
      const url = URL.createObjectURL(blob)
      try {
        const link = document.createElement('a')
        link.href = url
        link.download = filename
        link.style.display = 'none'
        document.body.appendChild(link)
        link.click()
        link.remove()
      } finally {
        URL.revokeObjectURL(url)
      }
      setExportComplete(true)
    } catch (cause) {
      setExportError(cause instanceof Error ? cause.message : 'Could not export transactions.')
    } finally { setExporting(false) }
  }

  return <div className="page-stack">
    <header className="page-heading"><div><p className="eyebrow">Local by design</p><h1>Settings</h1><p>Shape future categorization while keeping every stored transaction intact.</p></div></header>
    <section className="settings-management">
      <article className="panel management-card">
        <div className="setting-icon"><Tags size={22}/></div>
        <div><p className="eyebrow">Your taxonomy</p><h3>Custom categories</h3><p>New categories appear immediately in transaction editors, filters, and rules. Rename and delete are intentionally deferred.</p></div>
        <form className="inline-setting-form" onSubmit={createCategory}>
          <label>New category name<input aria-label="New category name" value={categoryName} maxLength={80} onChange={event => setCategoryName(event.target.value)} placeholder="e.g. Campus treats" /></label>
          <button className="button primary" disabled={busy || !categoryName.trim()}><Plus size={16}/> Add category</button>
        </form>
        <div className="category-cloud" aria-label="Available categories">{categories.map(category => <span key={category}>{category}</span>)}</div>
      </article>
      <article className="panel management-card rule-card">
        <div className="setting-icon"><Pencil size={22}/></div>
        <div><p className="eyebrow">Prospective automation</p><h3>Merchant rules</h3><p>Rules match one exact normalized merchant and apply only to future imports or automatic manual entries.</p></div>
        <form className="rule-form" onSubmit={saveRule}>
          <label>Merchant<input aria-label="Merchant" required value={merchant} onChange={event => setMerchant(event.target.value)} placeholder="SQ *Blue Bottle #1042 CA" /></label>
          <label>Rule category<select aria-label="Rule category" required value={effectiveRuleCategory} onChange={event => setRuleCategory(event.target.value)}>{categories.map(category => <option key={category}>{category}</option>)}</select></label>
          <button className="button primary" disabled={busy || !merchant.trim() || !effectiveRuleCategory}>{editing ? 'Save rule' : 'Add rule'}</button>
          {editing && <button type="button" className="button secondary" onClick={() => { setEditing(null); setMerchant('') }}>Cancel edit</button>}
        </form>
        <div className="rule-list">{rules.length ? rules.map(rule => <div className="rule-row" key={rule.id}><div><strong>{rule.merchant}</strong><span>{rule.category}</span></div><button className="icon-button subtle" aria-label={`Edit rule for ${rule.merchant}`} onClick={() => editRule(rule)}><Pencil size={16}/></button><button className="icon-button subtle danger-icon" aria-label={`Delete rule for ${rule.merchant}`} onClick={() => void deleteRule(rule)}><Trash2 size={16}/></button></div>) : <p className="empty-rules">No merchant rules yet.</p>}</div>
        <button className="text-button review-other" onClick={onReviewOther}>Review transactions categorized as Other</button>
      </article>
    </section>
    {error && <p className="form-error" role="alert">{error}</p>}
    <section className="settings-grid">
      <article className="panel setting-card"><div className="setting-icon"><ShieldCheck size={22}/></div><h3>Privacy boundary</h3><p>Ledger sends no transaction data to outside services. The API listens on your computer only.</p><span className="status-pill"><i/> Local storage active</span></article>
      <article className="panel setting-card"><div className="setting-icon"><Download size={22}/></div><h3>Data ownership</h3><p>Download every transaction as a spreadsheet-safe CSV for viewing and analysis.</p><button className="button secondary" disabled={exporting} onClick={() => void exportTransactions()}><Download size={16}/>{exporting ? 'Exporting…' : exportError ? 'Try export again' : 'Export all transactions'}</button>{exportError && <span className="export-message error" role="alert">{exportError}</span>}{exportComplete && <span className="export-message" role="status">Download started.</span>}</article>
      <article className="panel setting-card danger"><div className="setting-icon"><Trash2 size={22}/></div><h3>Delete all local data</h3><p>Remove transactions, import history, custom categories, and merchant rules. Built-in categories remain available.</p><button className="button danger-button" onClick={() => void onDeleteAll()}><Trash2 size={16}/> Delete all data</button></article>
    </section>
    <div className="hosting-warning"><AlertTriangle size={18}/><p><strong>Not configured for public hosting.</strong> This MVP has no user authentication or at-rest encryption. Keep the service bound to localhost.</p></div>
  </div>
}
