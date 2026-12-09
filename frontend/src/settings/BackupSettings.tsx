import { useState } from 'react'
import { Archive, Download, Upload } from 'lucide-react'

import { api } from '../lib/api'
import { downloadBlob } from '../lib/download'
import { useDialog } from '../lib/useDialog'
import type { BackupPreview } from '../types'

const summaryRows = [
  ['transactions', 'Transactions'],
  ['custom_categories', 'Custom categories'],
  ['merchant_rules', 'Merchant rules'],
  ['import_batches', 'Import batches'],
  ['recurring_reviews', 'Recurring reviews'],
  ['duplicate_reviews', 'Duplicate reviews'],
] as const

function RestoreBackupDialog({ onClose, onRestored }: {
  onClose: () => void
  onRestored: () => void
}) {
  const [selected, setSelected] = useState<{ file: File; preview: BackupPreview } | null>(null)
  const [busy, setBusy] = useState<'checking' | 'restoring' | null>(null)
  const [error, setError] = useState('')
  const dialog = useDialog(true, onClose, busy !== null)

  const review = async (file: File | undefined) => {
    setSelected(null)
    setError('')
    if (!file) return
    setBusy('checking')
    try {
      setSelected({ file, preview: await api.previewBackup(file) })
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Choose a valid Ledger backup file.')
    } finally {
      setBusy(null)
    }
  }

  const confirm = async () => {
    if (!selected || busy) return
    setBusy('restoring')
    setError('')
    try {
      await api.restoreBackup(selected.file, selected.preview.sha256)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not restore the backup.')
      return
    } finally {
      setBusy(null)
    }
    onRestored()
  }

  return <div className="modal-backdrop">
    <div ref={dialog} className="modal" role="dialog" aria-modal="true"
      aria-labelledby="restore-backup-title" aria-describedby="restore-backup-instructions">
      <h2 id="restore-backup-title">Restore backup</h2>
      <p id="restore-backup-instructions">Choose a Ledger backup and review its contents. Restore requires an empty Ledger.</p>
      <label className="backup-file">Backup file
        <input type="file" accept=".json,application/json" disabled={busy !== null}
          onChange={event => void review(event.target.files?.[0])} />
      </label>
      {busy === 'checking' && <p role="status">Validating the backup…</p>}
      {selected && <div className="backup-summary" aria-live="polite">
        <h3>Backup summary</h3>
        <p>Format version {selected.preview.version}</p>
        <dl>{summaryRows.map(([key, label]) => <div key={key}>
          <dt>{label}</dt><dd>{selected.preview.counts[key].toLocaleString()}</dd>
        </div>)}</dl>
      </div>}
      {error && <p className="form-error" role="alert">{error}</p>}
      <div className="modal-actions">
        <button type="button" className="button secondary" disabled={busy !== null}
          onClick={onClose}>Cancel</button>
        <button type="button" className="button primary" disabled={!selected || busy !== null}
          onClick={() => void confirm()}>{busy === 'restoring' ? 'Restoring…' : 'Confirm restore'}</button>
      </div>
    </div>
  </div>
}

export function BackupSettings({ onBackupRestored }: { onBackupRestored: () => void }) {
  const [restoring, setRestoring] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [message, setMessage] = useState('')
  const [downloadError, setDownloadError] = useState('')

  const download = async () => {
    setDownloading(true)
    setMessage('')
    setDownloadError('')
    try {
      downloadBlob(await api.downloadBackup())
      setMessage('Backup download started.')
    } catch (cause) {
      setDownloadError(cause instanceof Error ? cause.message : 'Could not download the backup.')
    } finally {
      setDownloading(false)
    }
  }

  return <article className="panel setting-card">
    <div className="setting-icon"><Archive size={22}/></div>
    <h3>Local backup</h3>
    <p>Save a copy of your Ledger data or restore it into an empty Ledger. The JSON file contains your financial data in plain text.</p>
    <div className="backup-actions">
      <button type="button" className="button secondary" disabled={downloading}
        onClick={() => void download()}><Download size={16}/>{downloading ? 'Preparing backup…' : 'Download backup'}</button>
      <button type="button" className="button secondary" onClick={() => {
        setMessage('')
        setRestoring(true)
      }}><Upload size={16}/> Restore backup</button>
    </div>
    {downloadError && <span className="export-message error" role="alert">{downloadError}</span>}
    {message && <span className="export-message" role="status">{message}</span>}
    {restoring && <RestoreBackupDialog
      onClose={() => setRestoring(false)}
      onRestored={() => {
        setRestoring(false)
        setMessage('Backup restored.')
        onBackupRestored()
      }}
    />}
  </article>
}
