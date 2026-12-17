import { formatCents } from '../lib/money'
import type { Transaction } from '../types'

function dateLabel(value: string) {
  return new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric' }).format(new Date(`${value}T12:00:00`))
}

function categoryTone(category: string) {
  const tones: Record<string, string> = {
    Groceries: 'sage', Subscriptions: 'gold', Income: 'green', Education: 'blue',
    Utilities: 'rust', 'Food and dining': 'rose', Shopping: 'violet',
  }
  return tones[category] ?? 'slate'
}

export function TransactionRow({ transaction, onEdit }: { transaction: Transaction; onEdit?: (transaction: Transaction) => void }) {
  return <div className="transaction-row">
    <div className="transaction-main">
      <strong>{transaction.description}</strong>
      <span>{dateLabel(transaction.date)} / {transaction.account || 'No account'}</span>
      {transaction.needs_review && <span className="review-label">Needs review</span>}
    </div>
    <span className={`category-chip ${categoryTone(transaction.category)}`}>{transaction.category}</span>
    <div className="amount-cell"><strong className={transaction.amount_cents > 0 ? 'money positive' : 'money'}>{formatCents(transaction.amount_cents)}</strong><span>{transaction.kind.replace('_', ' ')}</span></div>
    {onEdit && <button className="text-button edit-transaction" aria-label={`Edit ${transaction.description}`} onClick={() => onEdit(transaction)}>Edit</button>}
  </div>
}
