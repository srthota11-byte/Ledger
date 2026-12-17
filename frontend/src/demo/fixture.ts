import type { SpendingRange, Transaction } from '../types'

export const demoMonths: [SpendingRange, SpendingRange] = [
  { start_date: '2026-10-01', end_date: '2026-10-31' },
  { start_date: '2026-11-01', end_date: '2026-11-30' },
]

type Entry = [date: string, description: string, amount: number, category: string, kind?: Transaction['kind']]

const entries: Entry[] = [
  ['2026-10-01', 'Cedar Court rent', -145000, 'Housing'],
  ['2026-10-02', 'Alder Studio payroll', 248000, 'Income', 'income'],
  ['2026-10-03', 'Juniper Market', -7824, 'Groceries'],
  ['2026-10-04', 'Pine Street Coffee', -1280, 'Food and dining'],
  ['2026-10-06', 'Northline Transit', -5400, 'Transport'],
  ['2026-10-08', 'Clear Lake Electric', -6832, 'Utilities'],
  ['2026-10-09', 'Lantern Books', -3695, 'Shopping'],
  ['2026-10-11', 'Juniper Market', -9348, 'Groceries'],
  ['2026-10-13', 'Meadow Kitchen', -4765, 'Food and dining'],
  ['2026-10-15', 'Orbit Audio', -1199, 'Subscriptions'],
  ['2026-10-16', 'Alder Studio payroll', 248000, 'Income', 'income'],
  ['2026-10-19', 'Juniper Market', -6675, 'Groceries'],
  ['2026-10-22', 'Meadow Kitchen', -6540, 'Food and dining'],
  ['2026-10-24', 'Rainbird Home', -8995, 'Shopping'],
  ['2026-10-24', 'Rainbird Home refund', 3000, 'Shopping', 'refund'],
  ['2026-10-27', 'Savings transfer', -40000, 'Transfer', 'transfer'],
  ['2026-10-31', 'Juniper Market', -4710, 'Groceries'],
  ['2026-11-01', 'Cedar Court rent', -145000, 'Housing'],
  ['2026-11-02', 'Juniper Market', -8640, 'Groceries'],
  ['2026-11-04', 'Northline Transit', -5400, 'Transport'],
  ['2026-11-06', 'Alder Studio payroll', 248000, 'Income', 'income'],
  ['2026-11-07', 'Meadow Kitchen', -7825, 'Food and dining'],
  ['2026-11-08', 'Clear Lake Electric', -8648, 'Utilities'],
  ['2026-11-09', 'Lantern Books', -9875, 'Shopping'],
  ['2026-11-09', 'Lantern Books refund', 2400, 'Shopping', 'refund'],
  ['2026-11-12', 'Juniper Market', -12610, 'Groceries'],
  ['2026-11-14', 'Pine Street Coffee', -1925, 'Food and dining'],
  ['2026-11-15', 'Orbit Audio', -1199, 'Subscriptions'],
  ['2026-11-18', 'Juniper Market', -10480, 'Groceries'],
  ['2026-11-20', 'Alder Studio payroll', 248000, 'Income', 'income'],
  ['2026-11-22', 'Meadow Kitchen', -11080, 'Food and dining'],
  ['2026-11-25', 'Savings transfer', -40000, 'Transfer', 'transfer'],
  ['2026-11-28', 'Weekend market credit', 6200, 'Other', 'needs_review'],
  ['2026-11-30', 'Juniper Market', -10120, 'Groceries'],
]

export const records: readonly Transaction[] = entries.map(
  ([date, description, amount_cents, category, kind = 'expense'], index) => ({
    id: index + 1,
    date,
    description,
    merchant_normalized: description.toLowerCase().replace(/ refund$/, ''),
    amount_cents,
    category,
    kind,
    needs_review: kind === 'needs_review',
    account: 'Fictional checking',
    notes: null,
    created_at: `${date}T12:00:00Z`,
  }),
)
