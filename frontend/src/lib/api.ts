import type { Dashboard, Duplicate, ImportPreview, Recurring, Transaction, TransactionPage } from '../types'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, init)
  if (!response.ok) {
    const payload = await response.json().catch(() => ({ detail: 'The local service returned an error.' }))
    const detail = typeof payload.detail === 'string' ? payload.detail : payload.detail?.message
    throw new Error(detail ?? 'Something went wrong. Your data was not changed.')
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  dashboard: () => request<Dashboard>('/dashboard'),
  transactions: (query = '') => request<TransactionPage>(`/transactions${query ? `?${query}` : ''}`),
  categories: () => request<string[]>('/categories'),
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
  commitImport: (data: FormData) => request<{ imported_count: number }>('/imports/commit', { method: 'POST', body: data }),
}
