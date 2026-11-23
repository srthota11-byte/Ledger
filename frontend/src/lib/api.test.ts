import { afterEach, describe, expect, it, vi } from 'vitest'

import { api } from './api'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('import API errors', () => {
  it('preserves actionable row validation details from the server', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      detail: {
        message: 'Correct invalid rows before importing',
        errors: [{
          row_number: 4,
          field: 'amount',
          message: 'Invalid amount: not-money',
        }],
      },
    }), {
      status: 422,
      headers: { 'Content-Type': 'application/json' },
    })))

    const request = api.previewImport(new FormData())

    await expect(request).rejects.toMatchObject({
      message: 'Correct invalid rows before importing',
      rowErrors: [{
        row_number: 4,
        field: 'amount',
        message: 'Invalid amount: not-money',
      }],
    })
  })
})

describe('transaction export API', () => {
  it('returns the CSV blob and Ledger attachment filename', async () => {
    const csv = 'date,description,amount,category,kind,account,notes\r\n'
    const fetchMock = vi.fn().mockResolvedValue(new Response(csv, {
      status: 200,
      headers: {
        'Content-Type': 'text/csv; charset=utf-8',
        'Content-Disposition': 'attachment; filename="ledger-transactions-2026-11-23.csv"',
      },
    }))
    vi.stubGlobal('fetch', fetchMock)

    const result = await api.exportTransactions()

    expect(fetchMock).toHaveBeenCalledWith(
      'http://127.0.0.1:8000/api/transactions/export',
      undefined,
    )
    expect(result.filename).toBe('ledger-transactions-2026-11-23.csv')
    const content = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onerror = () => reject(reader.error)
      reader.onload = () => resolve(String(reader.result))
      reader.readAsText(result.blob)
    })
    expect(content).toBe(csv)
  })
})
