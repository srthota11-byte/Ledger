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
