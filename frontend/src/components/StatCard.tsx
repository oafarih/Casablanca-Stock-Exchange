import type { Change } from '../api.ts'
import { formatPct } from '../format.ts'

type Props = {
  label: string
  change: Change | null
  formatValue: (value: number) => string
}

export function StatCard({ label, change, formatValue }: Props) {
  return (
    <section className="panel stat-card" aria-label={label}>
      <h2 className="stat-label">{label}</h2>
      {change === null ? (
        <p className="stat-value">No data</p>
      ) : (
        <>
          <p className="stat-value">{formatValue(change.value)}</p>
          <Delta change={change} />
        </>
      )}
    </section>
  )
}

function Delta({ change }: { change: Change }) {
  if (change.pct_change === null || change.previous === null) {
    return <p className="stat-delta muted">No previous day</p>
  }
  const direction = change.pct_change > 0 ? 'up' : change.pct_change < 0 ? 'down' : 'flat'
  const arrow = direction === 'up' ? '▲' : direction === 'down' ? '▼' : '■'
  const word = direction === 'up' ? 'Up' : direction === 'down' ? 'Down' : 'Unchanged'
  return (
    <p className="stat-delta">
      <span className={`delta-${direction}`}>
        <span aria-hidden="true">{arrow}</span> <span className="visually-hidden">{word}</span>
        {formatPct(change.pct_change)}
      </span>{' '}
      <span className="muted">vs. previous trading day</span>
    </p>
  )
}
