export type Transaction = {
  id: number
  date: string
  description: string
  merchant_normalized: string
  amount_cents: number
  category: string
  kind: 'expense' | 'income' | 'transfer' | 'refund' | 'needs_review'
  needs_review?: boolean
  account: string | null
  notes: string | null
  created_at: string
}

export type Dashboard = {
  income_cents: number
  expense_cents: number
  net_cash_flow_cents: number
  unresolved_credit_count?: number
  unresolved_credit_cents?: number
  spending_by_category: { category: string; amount_cents: number }[]
  monthly_spending: { month: string; amount_cents: number }[]
  recent_transactions: Transaction[]
  largest_expenses: Transaction[]
}

export type TransactionPage = {
  items: Transaction[]
  total: number
  page: number
  page_size: number
  pages: number
}

export type Recurring = {
  merchant: string
  typical_amount_cents: number
  detected_amount_cents: number
  frequency: string
  detected_frequency: string
  amount_overridden: boolean
  cadence_overridden: boolean
  review_status: 'pending' | 'recurring' | 'reviewed' | 'dismissed'
  last_observed: string
  next_expected: string
  confidence: string
  occurrences: number
  evidence: string
}

export type Duplicate = {
  transaction_ids: [number, number]
  merchant: string
  amount_cents: number
  dates: [string, string]
  confidence: string
  evidence: string
  dismissed: boolean
}

export type DuplicateComparison = Duplicate & {
  records: [
    { id: number; description: string; date: string; amount_cents: number; account: string | null },
    { id: number; description: string; date: string; amount_cents: number; account: string | null },
  ]
}

export type MerchantRule = {
  id: number
  merchant: string
  category: string
}

export type ImportRowError = { row_number: number; field: string; message: string }

export type ImportPreview = {
  rows: Array<{
    row_number: number
    date: string
    description: string
    amount_cents: number
    account: string | null
  }>
  errors: ImportRowError[]
  columns: string[]
}


export type SpendingOperation = 'category' | 'compare'
export type SpendingRange = { start_date: string; end_date: string }

type SpendingCents = {
  expenses_cents: string
  refunds_cents: string
  refund_reversals_cents: string
  net_spending_cents: string
}

export type SpendingPeriod = SpendingCents & {
  range: SpendingRange
  categories: Array<SpendingCents & { category: string }>
  transfers_in_cents: string
  transfers_out_cents: string
  unresolved_credit_cents: string
  unresolved_credit_count: number
  excluded_activity_count: number
}

export type BudgetBaseline = SpendingPeriod & {
  unconfirmed_expenses_cents: string
  unconfirmed_expense_count: number
}

type BudgetLimit = { category: string; limit_cents: string }

export type BudgetInput = {
  income_cents: string
  target_savings_cents: string
  limits: BudgetLimit[]
  scenario: { category: string; move_cents: string } | null
}

type BudgetTotals = {
  income_cents: string
  spending_cents: string
  savings_cents: string
  allocated_cents: string
  remaining_cents: string
  limits: BudgetLimit[]
}

export type BudgetComparison = { base: BudgetTotals; scenario: BudgetTotals | null }

export type AskResult =
  | { kind: 'ledger'; operation: SpendingOperation; periods: SpendingPeriod[];
    change?: Pick<SpendingCents, 'expenses_cents' | 'net_spending_cents'> }
  | { kind: 'education'; title: string; topic: string; message: string }
  | { kind: 'clarification'; message: string }
  | { kind: 'unavailable'; reason: 'runtime' | 'invalid_output'; message: string }
