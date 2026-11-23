import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { api } from '../lib/api'
import type { ImportPreview } from '../types'
import { ImportModal } from './ImportModal'

const validPreview: ImportPreview = {
  columns: ['Date', 'Description', 'Amount'],
  rows: [{
    row_number: 2,
    date: '2026-11-01',
    description: 'Campus cafe',
    amount_cents: -875,
    account: null,
  }],
  errors: [],
}

function csvFile(contents: string, name = 'transactions.csv') {
  const file = new File([contents], name, { type: 'text/csv', lastModified: 1_795_000_000_000 })
  Object.defineProperty(file, 'slice', {
    value: () => ({ text: async () => contents }),
  })
  return file
}

async function chooseFile(file: File) {
  fireEvent.change(screen.getByLabelText(/choose a csv export/i), { target: { files: [file] } })
  await screen.findByText(file.name)
}

function formValue(form: FormData, key: string) {
  return form.get(key)
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('CSV import workflow', () => {
  it('uses the same signed mapping, file, and convention for preview and commit', async () => {
    const file = csvFile('Date,Description,Amount\n2026-11-01,Campus cafe,8.75\n')
    const preview = vi.spyOn(api, 'previewImport').mockResolvedValue(validPreview)
    const commit = vi.spyOn(api, 'commitImport').mockResolvedValue({
      imported_count: 1, already_processed: false,
    })
    render(<ImportModal onClose={() => undefined} onImported={() => undefined} />)
    await chooseFile(file)

    fireEvent.click(screen.getByRole('button', { name: /preview import/i }))
    await screen.findByRole('button', { name: /import 1 row/i })
    fireEvent.click(screen.getByRole('button', { name: /import 1 row/i }))

    await waitFor(() => expect(commit).toHaveBeenCalledOnce())
    const previewForm = preview.mock.calls[0][0]
    const commitForm = commit.mock.calls[0][0]
    expect(formValue(previewForm, 'file')).toBe(file)
    expect(formValue(commitForm, 'file')).toBe(file)
    expect(formValue(previewForm, 'mapping')).toBe(
      '{"date":"Date","description":"Description","amount":"Amount","account":null}',
    )
    expect(formValue(commitForm, 'mapping')).toBe(formValue(previewForm, 'mapping'))
    expect(formValue(previewForm, 'positive_is')).toBe('debit')
    expect(formValue(commitForm, 'positive_is')).toBe('debit')
  })

  it('builds a separate debit and credit mapping without a sign convention control', async () => {
    const file = csvFile(
      'Posted,Details,Debit,Credit,Account\n11/01/2026,Cafe,12.34,,Checking\n',
    )
    const preview = vi.spyOn(api, 'previewImport').mockResolvedValue({
      columns: ['Posted', 'Details', 'Debit', 'Credit', 'Account'],
      rows: [],
      errors: [],
    })
    render(<ImportModal onClose={() => undefined} onImported={() => undefined} />)
    await chooseFile(file)

    fireEvent.click(screen.getByRole('radio', { name: /separate debit and credit/i }))
    expect(screen.queryByLabelText(/positive amounts represent/i)).not.toBeInTheDocument()
    expect(within(screen.getByLabelText('Debit column')).getByRole('option', {
      name: 'Credit',
    })).toBeDisabled()
    expect(within(screen.getByLabelText('Credit column')).getByRole('option', {
      name: 'Debit',
    })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: /preview import/i }))

    await waitFor(() => expect(preview).toHaveBeenCalledOnce())
    expect(formValue(preview.mock.calls[0][0], 'mapping')).toBe(
      '{"date":"Posted","description":"Details","debit":"Debit","credit":"Credit","account":"Account"}',
    )
  })

  it('parses a BOM and a quoted header containing a comma as one selectable column', async () => {
    vi.spyOn(api, 'previewImport').mockResolvedValue(validPreview)
    render(<ImportModal onClose={() => undefined} onImported={() => undefined} />)

    await chooseFile(csvFile('\uFEFF"Posted, date",Description,Amount\n2026-11-01,Cafe,8.75\n'))

    expect(screen.getAllByRole('option', { name: 'Posted, date' }).length).toBeGreaterThan(0)
  })

  it('ignores a slow preview after the mapping configuration changes', async () => {
    let resolvePreview: (value: ImportPreview) => void = () => undefined
    vi.spyOn(api, 'previewImport').mockImplementation(() => new Promise(resolve => {
      resolvePreview = resolve
    }))
    render(<ImportModal onClose={() => undefined} onImported={() => undefined} />)
    await chooseFile(csvFile('Date,Description,Amount\n2026-11-01,Cafe,8.75\n'))

    fireEvent.click(screen.getByRole('button', { name: /preview import/i }))
    fireEvent.change(screen.getByLabelText(/positive amounts represent/i), {
      target: { value: 'credit' },
    })
    resolvePreview(validPreview)

    await waitFor(() => expect(screen.getByRole('button', { name: /preview import/i })).toBeEnabled())
    expect(screen.queryByRole('button', { name: /import 1 row/i })).not.toBeInTheDocument()
  })

  it('shows row-level validation details and blocks commit for an invalid preview', async () => {
    vi.spyOn(api, 'previewImport').mockResolvedValue({
      columns: ['Date', 'Description', 'Amount'],
      rows: [],
      errors: [{ row_number: 3, field: 'date', message: 'Date does not match a supported format' }],
    })
    const commit = vi.spyOn(api, 'commitImport')
    render(<ImportModal onClose={() => undefined} onImported={() => undefined} />)
    await chooseFile(csvFile('Date,Description,Amount\nnot-a-date,Cafe,8.75\n'))

    fireEvent.click(screen.getByRole('button', { name: /preview import/i }))

    expect(await screen.findByText(/row 3 · date/i)).toBeInTheDocument()
    expect(screen.getByText(/does not match a supported format/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^import/i })).not.toBeInTheDocument()
    expect(commit).not.toHaveBeenCalled()
  })

  it('blocks commit when a preview contains zero importable rows', async () => {
    vi.spyOn(api, 'previewImport').mockResolvedValue({
      columns: ['Date', 'Description', 'Amount'], rows: [], errors: [],
    })
    render(<ImportModal onClose={() => undefined} onImported={() => undefined} />)
    await chooseFile(csvFile('Date,Description,Amount\n'))

    fireEvent.click(screen.getByRole('button', { name: /preview import/i }))

    expect(await screen.findByText(/no importable rows/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^import 0 rows$/i })).not.toBeInTheDocument()
  })

  it('prevents duplicate preview submissions while a request is in flight', async () => {
    vi.spyOn(api, 'previewImport').mockImplementation(() => new Promise(() => undefined))
    render(<ImportModal onClose={() => undefined} onImported={() => undefined} />)
    await chooseFile(csvFile('Date,Description,Amount\n2026-11-01,Cafe,8.75\n'))

    const button = screen.getByRole('button', { name: /preview import/i })
    fireEvent.click(button)
    fireEvent.click(button)

    expect(api.previewImport).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('button', { name: /reading/i })).toBeDisabled()
  })

  it('reports an already-processed commit distinctly to its parent', async () => {
    vi.spyOn(api, 'previewImport').mockResolvedValue(validPreview)
    vi.spyOn(api, 'commitImport').mockResolvedValue({
      imported_count: 1, already_processed: true,
    })
    const imported = vi.fn()
    render(<ImportModal onClose={() => undefined} onImported={imported} />)
    await chooseFile(csvFile('Date,Description,Amount\n2026-11-01,Cafe,8.75\n'))

    fireEvent.click(screen.getByRole('button', { name: /preview import/i }))
    fireEvent.click(await screen.findByRole('button', { name: /import 1 row/i }))

    await waitFor(() => expect(imported).toHaveBeenCalledWith({
      imported_count: 1, already_processed: true,
    }))
  })
})
