export function formatCents(cents: number, compact = false): string {
  const sign = cents < 0 ? '-' : ''
  const absolute = Math.abs(cents)
  if (compact && absolute >= 100_000) {
    return `${sign}$${(absolute / 100_000).toFixed(1)}k`
  }
  const dollars = Math.floor(absolute / 100)
  const remainder = absolute % 100
  return `${sign}$${dollars.toLocaleString('en-US')}.${remainder.toString().padStart(2, '0')}`
}

export function formatExactCents(cents: string): string {
  const exact = BigInt(cents)
  const absolute = exact < 0n ? -exact : exact
  return `${exact < 0n ? '-' : ''}$${(absolute / 100n).toLocaleString('en-US')}.${String(absolute % 100n).padStart(2, '0')}`
}
