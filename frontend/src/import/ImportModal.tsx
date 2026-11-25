import { useRef, useState } from 'react'
import { AlertTriangle, FileUp, X } from 'lucide-react'

import { ApiError, api } from '../lib/api'
import { formatCents } from '../lib/money'
import { useDialog } from '../lib/useDialog'
import type { ImportPreview, ImportRowError } from '../types'
import { findHeader, parseCsvHeaders } from './csv'

type MappingMode = 'signed' | 'separate'
type PositiveConvention = 'debit' | 'credit'
type Mapping = {
  date: string
  description: string
  amount: string
  debit: string
  credit: string
  account: string
}
type CommitResult = { imported_count: number; already_processed: boolean }

const EMPTY_MAPPING: Mapping = {
  date: '', description: '', amount: '', debit: '', credit: '', account: '',
}

function mappingProblem(mode: MappingMode, mapping: Mapping) {
  if (!mapping.date || !mapping.description) return 'Choose date and description columns.'
  if (mode === 'signed' && !mapping.amount) return 'Choose an amount column.'
  if (mode === 'separate' && (!mapping.debit || !mapping.credit)) {
    return 'Choose both debit and credit columns.'
  }
  if (mode === 'separate' && mapping.debit === mapping.credit) {
    return 'Debit and credit must use different columns.'
  }
  return null
}

function mappingPayload(mode: MappingMode, mapping: Mapping) {
  if (mode === 'signed') {
    return {
      date: mapping.date,
      description: mapping.description,
      amount: mapping.amount,
      account: mapping.account || null,
    }
  }
  return {
    date: mapping.date,
    description: mapping.description,
    debit: mapping.debit,
    credit: mapping.credit,
    account: mapping.account || null,
  }
}

function ImportErrors({ errors }: { errors: ImportRowError[] }) {
  if (!errors.length) return null
  return <div className="import-error-list" role="alert">
    <div><AlertTriangle size={17} /><strong>Rows that need attention</strong></div>
    <ul>{errors.map(error => <li key={`${error.row_number}-${error.field}`}>
      <strong>Row {error.row_number} · {error.field}</strong>
      <span>{error.message}</span>
    </li>)}</ul>
  </div>
}

export function ImportModal({
  onClose,
  onImported,
}: {
  onClose: () => void
  onImported: (result: CommitResult) => void
}) {
  const [file, setFile] = useState<File | null>(null)
  const [columns, setColumns] = useState<string[]>([])
  const [mode, setModeState] = useState<MappingMode>('signed')
  const [mapping, setMappingState] = useState<Mapping>(EMPTY_MAPPING)
  const [positiveIs, setPositiveIsState] = useState<PositiveConvention>('debit')
  const [preview, setPreview] = useState<ImportPreview | null>(null)
  const [busy, setBusy] = useState<'preview' | 'commit' | null>(null)
  const [error, setError] = useState('')
  const [serverErrors, setServerErrors] = useState<ImportRowError[]>([])
  const configurationVersion = useRef(0)
  const fileSelectionVersion = useRef(0)
  const inFlight = useRef(false)

  const invalidatePreview = () => {
    configurationVersion.current += 1
    setPreview(null)
    setError('')
    setServerErrors([])
  }

  const updateMapping = (field: keyof Mapping, value: string) => {
    invalidatePreview()
    setMappingState(current => ({ ...current, [field]: value }))
  }

  const setMode = (nextMode: MappingMode) => {
    invalidatePreview()
    setModeState(nextMode)
  }

  const setPositiveIs = (value: PositiveConvention) => {
    invalidatePreview()
    setPositiveIsState(value)
  }

  const chooseFile = async (selected: File | null) => {
    const selection = fileSelectionVersion.current + 1
    fileSelectionVersion.current = selection
    invalidatePreview()
    setFile(selected)
    setColumns([])
    setMappingState(EMPTY_MAPPING)
    if (!selected) return
    try {
      const headers = parseCsvHeaders(await selected.slice(0, 4096).text())
      if (fileSelectionVersion.current !== selection) return
      setColumns(headers)
      setMappingState({
        date: findHeader(headers, ['date', 'posted']),
        description: findHeader(headers, ['description', 'details', 'merchant']),
        amount: findHeader(headers, ['amount']),
        debit: findHeader(headers, ['debit', 'withdrawal']),
        credit: findHeader(headers, ['credit', 'deposit']),
        account: findHeader(headers, ['account']),
      })
    } catch (cause) {
      if (fileSelectionVersion.current === selection) {
        setError(cause instanceof Error ? cause.message : 'Could not read the CSV header.')
      }
    }
  }

  const formData = (commit = false) => {
    const data = new FormData()
    data.append('file', file!)
    data.append('mapping', JSON.stringify(mappingPayload(mode, mapping)))
    if (mode === 'signed') data.append('positive_is', positiveIs)
    if (commit) data.append('idempotency_key', `${file!.name}-${file!.size}-${file!.lastModified}`)
    return data
  }

  const handleFailure = (cause: unknown) => {
    if (cause instanceof ApiError) {
      setError(cause.message)
      setServerErrors(cause.rowErrors)
    } else {
      setError(cause instanceof Error ? cause.message : 'The import request failed.')
      setServerErrors([])
    }
  }

  const runPreview = async () => {
    if (!file || mappingProblem(mode, mapping) || inFlight.current) return
    const version = configurationVersion.current
    inFlight.current = true
    setBusy('preview')
    setError('')
    setServerErrors([])
    try {
      const result = await api.previewImport(formData())
      if (configurationVersion.current === version) setPreview(result)
    } catch (cause) {
      if (configurationVersion.current === version) handleFailure(cause)
    } finally {
      inFlight.current = false
      setBusy(null)
    }
  }

  const commit = async () => {
    if (
      !file || !preview || preview.errors.length || !preview.rows.length
      || mappingProblem(mode, mapping) || inFlight.current
    ) return
    const version = configurationVersion.current
    inFlight.current = true
    setBusy('commit')
    setError('')
    setServerErrors([])
    try {
      const result = await api.commitImport(formData(true))
      if (configurationVersion.current === version) onImported(result)
    } catch (cause) {
      if (configurationVersion.current === version) handleFailure(cause)
    } finally {
      inFlight.current = false
      setBusy(null)
    }
  }

  const problem = mappingProblem(mode, mapping)
  const locked = busy === 'commit'
  const dialog = useDialog(true, onClose, locked)
  const optionList = (exclude?: string) => columns.map(column => (
    <option key={column} disabled={column === exclude}>{column}</option>
  ))

  return <div className="modal-backdrop"><div ref={dialog} className="modal import-modal" role="dialog" aria-modal="true" aria-label="Import transactions">
    <div className="modal-heading"><div><p className="eyebrow">Explicit, reviewable import</p><h2>Import a bank CSV</h2></div><button className="icon-button" disabled={locked} onClick={onClose} aria-label="Close"><X size={19}/></button></div>
    {!file ? <label className="drop-zone"><input type="file" accept=".csv,text/csv" onChange={event => void chooseFile(event.target.files?.[0] ?? null)}/><FileUp size={30}/><strong>Choose a CSV export</strong><span>Maximum 5 MiB · nothing is saved before review</span></label> : <>
      <div className="selected-file"><FileUp size={20}/><div><strong>{file.name}</strong><span>{Math.ceil(file.size / 1024)} KB</span></div><button className="text-button" disabled={locked} onClick={() => void chooseFile(null)}>Change</button></div>
      <fieldset className="mapping-mode"><legend>How does this file record amounts?</legend><label><input type="radio" name="mapping-mode" checked={mode === 'signed'} disabled={locked} onChange={() => setMode('signed')} /> One signed amount column</label><label><input type="radio" name="mapping-mode" checked={mode === 'separate'} disabled={locked} onChange={() => setMode('separate')} /> Separate debit and credit columns</label></fieldset>
      <div className="mapping-grid">
        <label>Date column<select value={mapping.date} disabled={locked} onChange={event => updateMapping('date', event.target.value)}><option value="">Select…</option>{optionList()}</select></label>
        <label>Description column<select value={mapping.description} disabled={locked} onChange={event => updateMapping('description', event.target.value)}><option value="">Select…</option>{optionList()}</select></label>
        {mode === 'signed' ? <label>Amount column<select value={mapping.amount} disabled={locked} onChange={event => updateMapping('amount', event.target.value)}><option value="">Select…</option>{optionList()}</select></label> : <>
          <label>Debit column<select value={mapping.debit} disabled={locked} onChange={event => updateMapping('debit', event.target.value)}><option value="">Select…</option>{optionList(mapping.credit)}</select></label>
          <label>Credit column<select value={mapping.credit} disabled={locked} onChange={event => updateMapping('credit', event.target.value)}><option value="">Select…</option>{optionList(mapping.debit)}</select></label>
        </>}
        <label>Account column <span>optional</span><select value={mapping.account} disabled={locked} onChange={event => updateMapping('account', event.target.value)}><option value="">None</option>{optionList()}</select></label>
        {mode === 'signed' && <label className="full">In this file, positive amounts represent<select value={positiveIs} disabled={locked} onChange={event => setPositiveIs(event.target.value as PositiveConvention)}><option value="debit">Money spent (debits)</option><option value="credit">Money received (credits)</option></select></label>}
      </div>
      {problem && <p className="mapping-hint">{problem}</p>}
      {preview && <div className="preview-box"><div><strong>{preview.rows.length} valid {preview.rows.length === 1 ? 'row' : 'rows'}</strong><span>{preview.errors.length ? `${preview.errors.length} ${preview.errors.length === 1 ? 'row needs' : 'rows need'} correction` : preview.rows.length ? 'Ready to import' : 'No importable rows'}</span></div>{preview.rows.slice(0, 3).map(row => <div className="preview-row" key={row.row_number}><span>{row.date}</span><strong>{row.description}</strong><span>{formatCents(row.amount_cents)}</span></div>)}<ImportErrors errors={preview.errors} /></div>}
    </>}
    {error && <p className="form-error" role="alert">{error}</p>}
    <ImportErrors errors={serverErrors} />
    <div className="modal-actions"><button className="button secondary" disabled={locked} onClick={onClose}>Cancel</button>{file && (!preview ? <button className="button primary" disabled={Boolean(busy) || Boolean(problem)} onClick={() => void runPreview()}>{busy === 'preview' ? 'Reading…' : 'Preview import'}</button> : preview.errors.length || !preview.rows.length ? <button className="button primary" disabled>Fix rows before import</button> : <button className="button primary" disabled={Boolean(busy)} onClick={() => void commit()}>{busy === 'commit' ? 'Importing…' : `Import ${preview.rows.length} ${preview.rows.length === 1 ? 'row' : 'rows'}`}</button>)}</div>
  </div></div>
}
