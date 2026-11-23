import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import App from './App'

describe('Ledger shell', () => {
  it('offers the primary financial workflows in accessible navigation', () => {
    render(<App />)

    expect(screen.getByRole('navigation', { name: /primary/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /overview/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /transactions/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /recurring/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /alerts/i })).toBeInTheDocument()
  })
})
