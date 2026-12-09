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


export type BackupPreview = {
  version: number
  sha256: string
  counts: {
    transactions: number
    custom_categories: number
    merchant_rules: number
    import_batches: number
    recurring_reviews: number
    duplicate_reviews: number
  }
}
