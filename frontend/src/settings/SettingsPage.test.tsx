import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { api } from '../lib/api'
import { SettingsPage } from './SettingsPage'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

function renderSettings(
  onExport = vi.fn<() => Promise<{ blob: Blob; filename: string }>>(),
  onBackupRestored = vi.fn(),
) {
  render(<SettingsPage
    categories={['Other']}
    rules={[]}
    onCreateCategory={vi.fn().mockResolvedValue(undefined)}
    onCreateRule={vi.fn().mockResolvedValue(undefined)}
    onUpdateRule={vi.fn().mockResolvedValue(undefined)}
    onDeleteRule={vi.fn().mockResolvedValue(undefined)}
    onReviewOther={vi.fn()}
    onExport={onExport}
    onBackupRestored={onBackupRestored}
    onDeleteAll={vi.fn().mockResolvedValue(undefined)}
  />)
}

describe('Settings transaction export', () => {
  it('shows a failed download and succeeds when the user retries', async () => {
    const exportTransactions = vi.fn()
      .mockRejectedValueOnce(new Error('The local export could not be created.'))
      .mockResolvedValueOnce({
        blob: new Blob(['date,description\r\n'], { type: 'text/csv' }),
        filename: 'ledger-transactions-2026-11-23.csv',
      })
    const createObjectURL = vi.fn().mockReturnValue('blob:ledger-export')
    const revokeObjectURL = vi.fn()
    vi.stubGlobal('URL', { ...URL, createObjectURL, revokeObjectURL })
    let clickedFilename = ''
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      clickedFilename = this.download
    })
    renderSettings(exportTransactions)

    fireEvent.click(screen.getByRole('button', { name: 'Export all transactions' }))
    expect(screen.getByRole('button', { name: 'Exporting…' })).toBeDisabled()
    expect(await screen.findByRole('alert')).toHaveTextContent('The local export could not be created.')

    fireEvent.click(screen.getByRole('button', { name: 'Try export again' }))

    await waitFor(() => expect(screen.getByText('Download started.')).toBeInTheDocument())
    expect(clickedFilename).toBe('ledger-transactions-2026-11-23.csv')
    expect(createObjectURL).toHaveBeenCalledTimes(1)
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:ledger-export')
  })
})


describe('Settings backup and restore', () => {
  const counts = {
    transactions: 4, import_batches: 2, custom_categories: 1,
    merchant_rules: 1, recurring_reviews: 1, duplicate_reviews: 1,
  }

  it('downloads a versioned JSON file', async () => {
    const backup = new Blob(['{"format":"ledger-backup","version":1}'], { type: 'application/json' })
    const download = vi.spyOn(api, 'downloadBackup').mockResolvedValue({
      blob: backup, filename: 'ledger-backup-2026-12-09.json',
    })
    const createObjectURL = vi.fn().mockReturnValue('blob:fictional-backup')
    const revokeObjectURL = vi.fn()
    vi.stubGlobal('URL', { ...URL, createObjectURL, revokeObjectURL })
    let filename = ''
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      filename = this.download
    })
    renderSettings()
    fireEvent.click(screen.getByRole('button', { name: 'Download backup' }))
    expect(await screen.findByText('Backup download started.')).toBeInTheDocument()
    expect(download).toHaveBeenCalledOnce()
    expect(createObjectURL).toHaveBeenCalledWith(backup)
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:fictional-backup')
    expect(filename).toBe('ledger-backup-2026-12-09.json')
  })

  it('reviews the validated backup, requires confirmation, and refreshes after success', async () => {
    const file = new File(['{}'], 'fictional-backup.json', { type: 'application/json' })
    const preview = vi.spyOn(api, 'previewBackup').mockResolvedValue({ version: 1, counts, sha256: 'digest' })
    const restore = vi.spyOn(api, 'restoreBackup').mockResolvedValue(undefined)
    const refresh = vi.fn()
    renderSettings(undefined, refresh)
    fireEvent.click(screen.getByRole('button', { name: 'Restore backup' }))
    expect(screen.getByRole('dialog', { name: 'Restore backup' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Confirm restore' })).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Backup file'), { target: { files: [file] } })
    expect(await screen.findByText('Transactions')).toBeInTheDocument()
    expect(screen.getByText('4')).toBeInTheDocument()
    expect(screen.getByText('Duplicate reviews')).toBeInTheDocument()
    expect(preview).toHaveBeenCalledWith(file)
    expect(restore).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Confirm restore' }))
    expect(await screen.findByText('Backup restored.')).toBeInTheDocument()
    expect(restore).toHaveBeenCalledWith(file, 'digest')
    expect(refresh).toHaveBeenCalledOnce()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('clears the old preview when another file fails validation and reports a populated destination', async () => {
    const preview = vi.spyOn(api, 'previewBackup')
      .mockResolvedValueOnce({ version: 1, counts, sha256: 'digest' })
      .mockRejectedValueOnce(new Error('This backup version is unsupported.'))
      .mockResolvedValueOnce({ version: 1, counts, sha256: 'new-digest' })
    const restore = vi.spyOn(api, 'restoreBackup').mockRejectedValue(
      new Error('Restore requires an empty Ledger database.'),
    )
    const refresh = vi.fn()
    renderSettings(undefined, refresh)
    fireEvent.click(screen.getByRole('button', { name: 'Restore backup' }))
    const input = screen.getByLabelText('Backup file')
    const valid = new File(['{}'], 'fictional-backup.json')
    fireEvent.change(input, { target: { files: [valid] } })
    await screen.findByText('Transactions')
    fireEvent.change(input, { target: { files: [new File(['{}'], 'older.json')] } })
    expect(await screen.findByRole('alert')).toHaveTextContent('version is unsupported')
    expect(screen.queryByText('Transactions')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Confirm restore' })).toBeDisabled()
    expect(restore).not.toHaveBeenCalled()

    fireEvent.change(input, { target: { files: [valid] } })
    await screen.findByText('Transactions')
    fireEvent.click(screen.getByRole('button', { name: 'Confirm restore' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('empty Ledger database')
    expect(preview).toHaveBeenCalledTimes(3)
    expect(restore).toHaveBeenCalledWith(valid, 'new-digest')
    expect(refresh).not.toHaveBeenCalled()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })
})
