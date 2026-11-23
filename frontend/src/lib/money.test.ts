import { describe, expect, it } from 'vitest'

import { formatCents } from './money'

describe('formatCents', () => {
  it('formats integer cents without floating-point calculations', () => {
    expect(formatCents(123456)).toBe('$1,234.56')
    expect(formatCents(-1234)).toBe('-$12.34')
  })
})
