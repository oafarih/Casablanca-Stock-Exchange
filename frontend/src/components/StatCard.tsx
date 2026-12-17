import type { Change } from '../api.ts'
import { PctChange } from './PctChange.tsx'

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
          <Delta change={change} formatValue={formatValue} />
        </>
      )}
    </section>
  )
}

function Delta({ change, formatValue }: { change: Change; formatValue: (value: number) => string }) {
  if (change.previous === null) {
    return <p className="stat-delta muted">No previous day</p>
  }
  if (change.pct_change === null) {
    return <p className="stat-delta muted">Previous trading day: {formatValue(change.previous)}</p>
  }
  return (
    <p className="stat-delta">
      <PctChange value={change.pct_change} /> <span className="muted">vs. previous trading day</span>
    </p>
  )
}
