import type {
  Dashboard,
  Duplicate,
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
    throw new ApiError(message, rowErrors)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  dashboard: () => request<Dashboard>('/dashboard'),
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
  recurring: () => request<Recurring[]>('/insights/recurring'),
  duplicates: () => request<Duplicate[]>('/insights/duplicates'),
  loadDemo: () => request<{ created: number; fictional: boolean }>('/demo', { method: 'POST' }),
  deleteAll: () => request<void>('/settings/data', { method: 'DELETE' }),
  createTransaction: (data: Record<string, unknown>) => request<Transaction>('/transactions', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  }),
  updateTransaction: (id: number, data: Record<string, unknown>) => request<Transaction>(`/transactions/${id}`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  }),
  previewImport: (data: FormData) => request<ImportPreview>('/imports/preview', { method: 'POST', body: data }),
  commitImport: (data: FormData) => request<{
    imported_count: number
    already_processed: boolean
  }>('/imports/commit', { method: 'POST', body: data }),
}
