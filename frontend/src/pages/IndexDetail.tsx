import { useCallback, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router'
import { fetchIndexHistory, fetchIndices } from '../api.ts'
import type { Change, IndexSummary } from '../api.ts'
import { ChipGroup } from '../components/ChipGroup.tsx'
import { PctChange } from '../components/PctChange.tsx'
import { StatCard } from '../components/StatCard.tsx'
import { TimeSeriesChart } from '../components/TimeSeriesChart.tsx'
import type { Series } from '../components/TimeSeriesChart.tsx'
import { formatDate, formatIndex } from '../format.ts'
import { RANGES, buildSeries, rangeStart } from '../series.ts'
import type { RangeKey } from '../series.ts'
import { ACCENT } from '../theme.ts'
import { useApi } from '../useApi.ts'

const CLOSE_SERIES: Series[] = [{ key: 'value', name: 'Close', color: ACCENT, area: true }]
const GROUP_LABELS = { broad: 'Broad market index', sector: 'Sector index' } as const

export function IndexDetailPage() {
  const { name = '' } = useParams()
  return <IndexLoader key={name} name={name} />
}

function IndexLoader({ name }: { name: string }) {
  const indices = useApi(fetchIndices)
  const loadHistory = useCallback((signal: AbortSignal) => fetchIndexHistory([name], signal), [name])
  const history = useApi(loadHistory)

  const error = indices.error ?? history.error
  if (error) {
    return <p className="status">Couldn't load {name} ({error}). Is the API running?</p>
  }
  if (indices.data === null || history.data === null) {
    return <p className="status">Loading {name}…</p>
  }
  const summary = indices.data.find((row) => row.name === name)
  if (summary === undefined) {
    return (
      <div className="status">
        <p>No index named “{name}”.</p>
        <Link to="/indices" className="back-link">
          ← All indices
        </Link>
      </div>
    )
  }
  const points = history.data[0]?.points ?? []
  return <IndexView summary={summary} rows={points} />
}

function closeChange(summary: IndexSummary): Change {
  return {
    date: summary.date,
    value: summary.close,
    previous: summary.day_change === null ? null : summary.close / (1 + summary.day_change / 100),
    pct_change: summary.day_change,
  }
}

function IndexView({ summary, rows }: { summary: IndexSummary; rows: { date: string; close: number }[] }) {
  const [range, setRange] = useState<RangeKey>('1Y')
  const start = rangeStart(summary.date, range)
  const points = useMemo(() => buildSeries(rows, 'close', null, start), [rows, start])
  const returns = [
    ['1 month', summary.month_return],
    ['Year to date', summary.ytd_return],
    ['1 year', summary.year_return],
  ] as const

  return (
    <>
      <Link to="/indices" className="back-link">
        ← All indices
      </Link>
      <div className="page-heading">
        <h1>{summary.name}</h1>
        <p className="muted">
          {GROUP_LABELS[summary.group]} · Latest bulletin: {formatDate(summary.date)}
        </p>
      </div>

      <div className="stat-grid">
        <StatCard label="Close" change={closeChange(summary)} formatValue={formatIndex} />
        <section className="panel stat-card" aria-label="Returns">
          <h2 className="stat-label">Returns</h2>
          <div className="returns-grid">
            {returns.map(([label, value]) => (
              <div key={label}>
                <span className="muted">{label}</span>
                <strong>{value === null ? 'No data' : <PctChange value={value} />}</strong>
              </div>
            ))}
          </div>
        </section>
      </div>

      <div className="filter-row">
        <ChipGroup label="Range" options={RANGES} value={range} onChange={setRange} />
      </div>

      <TimeSeriesChart
        title={summary.name}
        points={points}
        series={CLOSE_SERIES}
        formatValue={formatIndex}
        compactAxis={false}
      />
    </>
  )
}
