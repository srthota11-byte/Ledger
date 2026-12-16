import type {
  AskResult,
  BudgetBaseline,
  BudgetComparison,
  BudgetInput,
  SpendingOperation,
  SpendingRange,
  Dashboard,
  Duplicate,
  DuplicateComparison,
  ImportPreview,
  ImportRowError,
  MerchantRule,
  Recurring,
  Transaction,
  TransactionPage,
} from '../types'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000/api'

export class ApiError extends Error {
  rowErrors: ImportRowError[]

  constructor(message: string, rowErrors: ImportRowError[] = []) {
    super(message)
    this.name = 'ApiError'
    this.rowErrors = rowErrors
  }
}

function isRowError(value: unknown): value is ImportRowError {
  if (!value || typeof value !== 'object') return false
  const candidate = value as Record<string, unknown>
  return typeof candidate.row_number === 'number'
    && typeof candidate.field === 'string'
    && typeof candidate.message === 'string'
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, init)
  if (!response.ok) {
    throw await apiError(response)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

async function apiError(response: Response) {
  const payload = await response.json().catch(() => null) as {
    detail?: string | { message?: string; errors?: unknown[] }
  } | null
  const detail = payload?.detail
  const message = typeof detail === 'string'
    ? detail
    : detail?.message ?? 'Something went wrong. Your data was not changed.'
  const rowErrors = typeof detail === 'object' && Array.isArray(detail?.errors)
    ? detail.errors.filter(isRowError)
    : []
  return new ApiError(message, rowErrors)
}

export const api = {
  budgetBaseline: (month: string) => request<BudgetBaseline>('/ask-ai/budget/baseline', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ month }),
  }),
  calculateBudget: (draft: BudgetInput) => request<BudgetComparison>('/ask-ai/budget/calculate', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(draft),
  }),
  askQuestion: (question: string) => request<AskResult>('/ask-ai/question', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question }),
  }),
  askPreset: (operation: SpendingOperation, first: SpendingRange, second?: SpendingRange) =>
    request<AskResult>('/ask-ai/preset', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ operation, first, second }),
    }),
  dashboard: (query = '') => request<Dashboard>(`/dashboard${query ? `?${query}` : ''}`),
  transactions: (query = '') => request<TransactionPage>(`/transactions${query ? `?${query}` : ''}`),
  categories: () => request<string[]>('/categories'),
  createCategory: (name: string) => request<{ name: string }>('/categories', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }),
  }),
  merchantRules: () => request<MerchantRule[]>('/merchant-rules'),
  createMerchantRule: (data: { merchant: string; category: string }) => request<MerchantRule>('/merchant-rules', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  }),
  updateMerchantRule: (id: number, data: { merchant: string; category: string }) => request<MerchantRule>(`/merchant-rules/${id}`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  }),
  deleteMerchantRule: (id: number) => request<void>(`/merchant-rules/${id}`, { method: 'DELETE' }),
  recurring: (includeDismissed = false) => request<Recurring[]>(`/insights/recurring${includeDismissed ? '?include_dismissed=true' : ''}`),
  reviewRecurring: (data: { merchant: string; decision: 'recurring' | 'reviewed' | 'dismissed'; expected_amount_cents?: number; cadence?: string }) => request<Recurring>('/insights/recurring/review', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  }),
  resetRecurring: (merchant: string) => request<Recurring>('/insights/recurring/reset', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ merchant }),
  }),
  duplicates: (includeDismissed = false) => request<Duplicate[]>(`/insights/duplicates${includeDismissed ? '?include_dismissed=true' : ''}`),
  compareDuplicate: ([leftId, rightId]: [number, number]) => request<DuplicateComparison>(`/insights/duplicates/compare?left_id=${leftId}&right_id=${rightId}`),
  dismissDuplicate: (transactionIds: [number, number]) => request<Duplicate>('/insights/duplicates/dismiss', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ transaction_ids: transactionIds }),
  }),
  restoreDuplicate: (transactionIds: [number, number]) => request<Duplicate>('/insights/duplicates/restore', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ transaction_ids: transactionIds }),
  }),
  loadDemo: () => request<{ created: number; fictional: boolean }>('/demo', { method: 'POST' }),
  deleteAll: () => request<void>('/settings/data', { method: 'DELETE' }),
  createTransaction: (data: Record<string, unknown>) => request<Transaction>('/transactions', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  }),
  updateTransaction: (id: number, data: Record<string, unknown>) => request<Transaction>(`/transactions/${id}`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  }),
  exportTransactions: async () => {
    const response = await fetch(`${API_URL}/transactions/export`, undefined)
    if (!response.ok) throw await apiError(response)
    const disposition = response.headers.get('Content-Disposition') ?? ''
    const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1]
      ?? 'ledger-transactions.csv'
    return { blob: await response.blob(), filename }
  },
  previewImport: (data: FormData) => request<ImportPreview>('/imports/preview', { method: 'POST', body: data }),
  commitImport: (data: FormData) => request<{
    imported_count: number
    already_processed: boolean
  }>('/imports/commit', { method: 'POST', body: data }),
}
