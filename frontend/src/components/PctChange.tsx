import { formatPct } from '../format.ts'

export function PctChange({ value }: { value: number }) {
  const direction = value > 0 ? 'up' : value < 0 ? 'down' : 'flat'
  const arrow = direction === 'up' ? '▲' : direction === 'down' ? '▼' : '■'
  const word = direction === 'up' ? 'Up' : direction === 'down' ? 'Down' : 'Unchanged'
  return (
    <span className={`delta-${direction}`}>
      <span aria-hidden="true">{arrow}</span> <span className="visually-hidden">{word}</span>
      {formatPct(value)}
    </span>
  )
}
