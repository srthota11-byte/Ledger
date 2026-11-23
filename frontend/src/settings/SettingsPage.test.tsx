import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { SettingsPage } from './SettingsPage'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

function renderSettings(onExport: () => Promise<{ blob: Blob; filename: string }>) {
  render(<SettingsPage
    categories={['Other']}
    rules={[]}
    onCreateCategory={vi.fn().mockResolvedValue(undefined)}
    onCreateRule={vi.fn().mockResolvedValue(undefined)}
    onUpdateRule={vi.fn().mockResolvedValue(undefined)}
    onDeleteRule={vi.fn().mockResolvedValue(undefined)}
    onReviewOther={vi.fn()}
    onExport={onExport}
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
