import type { AskResult, Dashboard, SpendingOperation, SpendingPeriod, SpendingRange, Transaction, TransactionPage } from '../types'
import { records } from './fixture'

export const demoCategories = [...new Set(records.map(record => record.category))].sort()

function matchingDates({ start_date, end_date }: SpendingRange) {
  return records.filter(({ date }) => (!start_date || date >= start_date) && (!end_date || date <= end_date))
}

function queryRange(params: URLSearchParams): SpendingRange {
  return { start_date: params.get('start_date') ?? '', end_date: params.get('end_date') ?? '' }
}

function isExpense(record: Transaction) {
  return record.kind === 'expense' && record.amount_cents < 0
}

function sumAmounts(rows: Transaction[], match: (item: Transaction) => boolean) {
  return rows.reduce((cents, item) => match(item) ? cents + item.amount_cents : cents, 0)
}

function spending(rows: Transaction[]) {
  const expenses_cents = -sumAmounts(rows, isExpense)
  const refunds_cents = sumAmounts(rows, item => item.kind === 'refund' && item.amount_cents > 0)
  const refund_reversals_cents = -sumAmounts(rows, item => item.kind === 'refund' && item.amount_cents < 0)
  return { expenses_cents, refunds_cents, refund_reversals_cents,
    net_spending_cents: expenses_cents - refunds_cents + refund_reversals_cents }
}

function groupBy(rows: Transaction[], key: (item: Transaction) => string) {
  const groups = new Map<string, Transaction[]>()
  for (const record of rows) {
    if (!isExpense(record) && record.kind !== 'refund') continue
    const label = key(record)
    const group = groups.get(label)
    if (group) group.push(record)
    else groups.set(label, [record])
  }
  return [...groups.entries()].sort(([left], [right]) => left.localeCompare(right))
}

function dateOrder(left: Transaction, right: Transaction) {
  return left.date.localeCompare(right.date) || left.id - right.id
}

async function dashboard(query = ''): Promise<Dashboard> {
  const rows = matchingDates(queryRange(new URLSearchParams(query)))
  const income = sumAmounts(rows, item => item.kind === 'income' && item.amount_cents > 0)
  const expenses = spending(rows).net_spending_cents
  return {
    income_cents: income,
    expense_cents: expenses,
    net_cash_flow_cents: income - expenses,
    unresolved_credit_count: rows.filter(item => item.needs_review).length,
    unresolved_credit_cents: sumAmounts(rows, item => !!item.needs_review),
    spending_by_category: groupBy(rows, item => item.category)
      .map(([category, items]) => ({ category, amount_cents: spending(items).net_spending_cents }))
      .sort((left, right) => right.amount_cents - left.amount_cents),
    monthly_spending: groupBy(rows, item => item.date.slice(0, 7))
      .map(([month, items]) => ({ month, amount_cents: spending(items).net_spending_cents })),
    recent_transactions: rows.sort((left, right) => dateOrder(right, left)).slice(0, 6),
    largest_expenses: rows.filter(isExpense)
      .sort((left, right) => left.amount_cents - right.amount_cents || left.id - right.id).slice(0, 5),
  }
}

async function transactions(query = ''): Promise<TransactionPage> {
  const params = new URLSearchParams(query)
  const search = params.get('search')?.trim().toLowerCase()
  const category = params.get('category')
  const reviewOnly = params.get('needs_review') === 'true'
  const rows = matchingDates(queryRange(params)).filter(item =>
    (!search || item.description.toLowerCase().includes(search) || item.merchant_normalized.includes(search))
      && (!category || item.category === category) && (!reviewOnly || item.needs_review))
  const sort = params.get('sort') ?? 'date_desc'
  const direction = sort.endsWith('_asc') ? 1 : -1
  rows.sort((left, right) => direction * (sort.startsWith('amount')
    ? left.amount_cents - right.amount_cents || left.id - right.id
    : dateOrder(left, right)))
  const page = Number(params.get('page') ?? 1)
  const page_size = 25
  return { page, page_size, total: rows.length, pages: Math.max(1, Math.ceil(rows.length / page_size)),
    items: rows.slice((page - 1) * page_size, page * page_size) }
}

function wireSpending(figures: ReturnType<typeof spending>) {
  return { expenses_cents: String(figures.expenses_cents), refunds_cents: String(figures.refunds_cents),
    refund_reversals_cents: String(figures.refund_reversals_cents), net_spending_cents: String(figures.net_spending_cents) }
}

function spendingPeriod(range: SpendingRange) {
  const rows = matchingDates(range)
  const figures = spending(rows)
  const period: SpendingPeriod = {
    range, ...wireSpending(figures),
    categories: groupBy(rows, item => item.category)
      .map(([category, items]) => ({ category, ...wireSpending(spending(items)) })),
    transfers_in_cents: String(sumAmounts(rows, item => item.kind === 'transfer' && item.amount_cents > 0)),
    transfers_out_cents: String(-sumAmounts(rows, item => item.kind === 'transfer' && item.amount_cents < 0)),
    unresolved_credit_cents: String(sumAmounts(rows, item => !!item.needs_review)),
    unresolved_credit_count: rows.filter(item => item.needs_review).length,
    excluded_activity_count: rows.filter(item => !item.needs_review
      && item.kind !== 'transfer' && item.kind !== 'refund' && !isExpense(item)).length,
  }
  return { figures, period }
}

async function askPreset(operation: SpendingOperation, first: SpendingRange, second?: SpendingRange): Promise<AskResult> {
  const initial = spendingPeriod(first)
  if (operation === 'category') return { kind: 'ledger', operation, periods: [initial.period] }
  if (!second) return { kind: 'clarification', message: 'Choose two complete date ranges to compare spending.' }
  const next = spendingPeriod(second)
  return {
    kind: 'ledger', operation, periods: [initial.period, next.period],
    change: {
      expenses_cents: String(next.figures.expenses_cents - initial.figures.expenses_cents),
      net_spending_cents: String(next.figures.net_spending_cents - initial.figures.net_spending_cents),
    },
  }
}

export const demo = { dashboard, transactions, askPreset }
