import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { InsightsPage } from './InsightsPage'
import { api } from '../lib/api'
import type { Duplicate, DuplicateComparison, Recurring } from '../types'

const recurring: Recurring = {
  merchant: 'FICTIONAL STREAM', typical_amount_cents: -1599, detected_amount_cents: -1599,
  frequency: 'monthly', detected_frequency: 'monthly', amount_overridden: false,
  cadence_overridden: false, review_status: 'pending', last_observed: '2026-10-05',
  next_expected: '2026-11-05', confidence: 'medium', occurrences: 3,
  evidence: '3 similar charges spaced 31 and 30 days apart',
}

const duplicate: Duplicate = {
  transaction_ids: [11, 12], merchant: 'FICTIONAL CAFE', amount_cents: -875,
  dates: ['2026-11-20', '2026-11-20'], confidence: 'high',
  evidence: 'Same merchant, amount, account, and same day', dismissed: false,
}

const comparison: DuplicateComparison = {
  ...duplicate,
  records: [
    { id: 11, description: 'Fictional Cafe', date: '2026-11-20', amount_cents: -875, account: 'Checking' },
    { id: 12, description: 'Fictional Cafe', date: '2026-11-20', amount_cents: -875, account: 'Checking' },
  ],
}

afterEach(() => { cleanup(); vi.restoreAllMocks() })

describe('insight review workflows', () => {
  it('enters and exits recurring and asynchronous comparison dialogs with return focus', async () => {
    const changed = vi.fn().mockResolvedValue(undefined)
    const recurringView = render(<InsightsPage title="Recurring" eyebrow="Review" description="Review" recurring={[recurring]} onChanged={changed}/>)
    const review = screen.getByRole('button', { name: 'Review pattern' })
    review.focus(); fireEvent.click(review)
    expect(screen.getByRole('button', { name: 'Close' })).toHaveFocus()
    fireEvent.keyDown(document.activeElement!, { key: 'Escape' })
    expect(review).toHaveFocus()
    recurringView.unmount()
    vi.spyOn(api, 'compareDuplicate').mockResolvedValue(comparison)
    render(<InsightsPage title="Duplicates" eyebrow="Review" description="Review" duplicates={[duplicate]} onChanged={changed}/>)
    const compare = screen.getByRole('button', { name: 'Compare records' })
    compare.focus(); fireEvent.click(compare)
    await screen.findByRole('dialog', { name: 'Compare potential duplicate' })
    expect(screen.getByRole('button', { name: 'Close' })).toHaveFocus()
    fireEvent.keyDown(document.activeElement!, { key: 'Escape' })
    expect(compare).toHaveFocus()
  })
  it('saves integer-cent recurring overrides once and refreshes active insights', async () => {
    let resolveSave!: (value: Recurring) => void
    const save = vi.spyOn(api, 'reviewRecurring').mockReturnValue(new Promise(resolve => { resolveSave = resolve }))
    const changed = vi.fn().mockResolvedValue(undefined)
    render(<InsightsPage title="Recurring payments" eyebrow="Patterns" description="Review" recurring={[recurring]} onChanged={changed}/>)

    fireEvent.click(screen.getByRole('button', { name: 'Review pattern' }))
    fireEvent.change(screen.getByLabelText('Expected amount in dollars'), { target: { value: '19.99' } })
    fireEvent.change(screen.getByLabelText('Cadence'), { target: { value: 'quarterly' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save overrides' }))
    fireEvent.click(screen.getByRole('button', { name: 'Saving…' }))

    expect(save).toHaveBeenCalledTimes(1)
    expect(save).toHaveBeenCalledWith({
      merchant: 'FICTIONAL STREAM', decision: 'reviewed',
      expected_amount_cents: -1999, cadence: 'quarterly',
    })
    resolveSave({ ...recurring, typical_amount_cents: -1999, frequency: 'quarterly', review_status: 'reviewed' })
    await waitFor(() => expect(changed).toHaveBeenCalledTimes(1))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('dismisses a recurring pattern and can reset it from dismissed reviews', async () => {
    vi.spyOn(api, 'reviewRecurring').mockResolvedValue({ ...recurring, review_status: 'dismissed' })
    vi.spyOn(api, 'recurring').mockResolvedValue([{ ...recurring, review_status: 'dismissed' }])
    const reset = vi.spyOn(api, 'resetRecurring').mockResolvedValue(recurring)
    const changed = vi.fn().mockResolvedValue(undefined)
    render(<InsightsPage title="Recurring payments" eyebrow="Patterns" description="Review" recurring={[recurring]} onChanged={changed}/>)

    fireEvent.click(screen.getByRole('button', { name: 'Review pattern' }))
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss' }))
    await waitFor(() => expect(changed).toHaveBeenCalledTimes(1))
    fireEvent.click(screen.getByRole('button', { name: 'View dismissed' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Review dismissed pattern' }))
    fireEvent.click(screen.getByRole('button', { name: 'Reset to detected' }))

    await waitFor(() => expect(reset).toHaveBeenCalledWith('FICTIONAL STREAM'))
  })

  it('dismisses and restores a canonical duplicate pair without changing records', async () => {
    vi.spyOn(api, 'compareDuplicate')
      .mockResolvedValueOnce(comparison)
      .mockResolvedValueOnce({ ...comparison, dismissed: true })
    const dismiss = vi.spyOn(api, 'dismissDuplicate').mockResolvedValue({ ...duplicate, dismissed: true })
    vi.spyOn(api, 'duplicates').mockResolvedValue([{ ...duplicate, dismissed: true }])
    const restore = vi.spyOn(api, 'restoreDuplicate').mockResolvedValue(duplicate)
    const changed = vi.fn().mockResolvedValue(undefined)
    render(<InsightsPage title="Potential duplicates" eyebrow="Review" description="Compare" duplicates={[duplicate]} onChanged={changed}/>)

    fireEvent.click(screen.getByRole('button', { name: 'Compare records' }))
    const firstDialog = await screen.findByRole('dialog', { name: 'Compare potential duplicate' })
    expect(within(firstDialog).getAllByText('Fictional Cafe')).toHaveLength(2)
    fireEvent.click(within(firstDialog).getByRole('button', { name: 'Dismiss alert' }))
    await waitFor(() => expect(dismiss).toHaveBeenCalledWith([11, 12]))

    fireEvent.click(screen.getByRole('button', { name: 'View dismissed' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Compare records' }))
    const restoredDialog = await screen.findByRole('dialog', { name: 'Compare potential duplicate' })
    fireEvent.click(within(restoredDialog).getByRole('button', { name: 'Restore alert' }))
    await waitFor(() => expect(restore).toHaveBeenCalledWith([11, 12]))
  })

  it('shows a recoverable error if a comparison became stale', async () => {
    vi.spyOn(api, 'compareDuplicate').mockRejectedValue(new Error('One or both transactions no longer exist'))
    const changed = vi.fn().mockResolvedValue(undefined)
    render(<InsightsPage title="Potential duplicates" eyebrow="Review" description="Compare" duplicates={[duplicate]} onChanged={changed}/>)

    fireEvent.click(screen.getByRole('button', { name: 'Compare records' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('One or both transactions no longer exist')
    expect(changed).toHaveBeenCalledTimes(1)
  })
})
