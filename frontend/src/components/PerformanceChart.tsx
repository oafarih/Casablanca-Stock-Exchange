import { useMemo } from 'react'
import type { IndexPerformance } from '../api.ts'
import { formatDate, formatSignedPct } from '../format.ts'
import { shortIndexName } from '../indices.ts'
import { RankedBarChart } from './RankedBarChart.tsx'
import type { RankedRow } from './RankedBarChart.tsx'

type Props = {
  title: string
  rows: IndexPerformance[]
  benchmark: IndexPerformance | null
}

export function PerformanceChart({ title, rows, benchmark }: Props) {
  const data = useMemo<RankedRow[]>(
    () =>
      rows
        .filter((row): row is IndexPerformance & { pct_change: number } => row.pct_change !== null)
        .map((row) => ({
          key: row.name,
          label: shortIndexName(row.name),
          value: row.pct_change,
          title: row.name,
          detail: `${formatDate(row.start_date)} to ${formatDate(row.end_date)}`,
        }))
        .sort((left, right) => right.value - left.value),
    [rows],
  )
  const first = rows.find((row) => row.pct_change !== null)
  const benchmarkValue = benchmark?.pct_change ?? null
  return (
    <RankedBarChart
      title={title}
      note={first ? `Change in close from ${formatDate(first.start_date)} to ${formatDate(first.end_date)}` : null}
      rows={data}
      formatValue={formatSignedPct}
      axisSuffix="%"
      labelHeader="Index"
      valueHeader="Change"
      emptyText="No index data in this range."
      reference={benchmarkValue === null ? null : { value: benchmarkValue, label: `MASI ${formatSignedPct(benchmarkValue)}` }}
    />
  )
}
