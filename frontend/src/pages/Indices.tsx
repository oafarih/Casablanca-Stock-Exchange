import { useCallback, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { fetchIndexHistory, fetchIndexPerformance, fetchIndices } from '../api.ts'
import type { IndexSummary } from '../api.ts'
import { ChipGroup } from '../components/ChipGroup.tsx'
import { PctChange } from '../components/PctChange.tsx'
import { PerformanceChart } from '../components/PerformanceChart.tsx'
import { SortHeader } from '../components/SortHeader.tsx'
import type { Column } from '../components/SortHeader.tsx'
import { TimeSeriesChart } from '../components/TimeSeriesChart.tsx'
import { formatDate, formatIndex } from '../format.ts'
import { MAX_COMPARED, addCompared, initialCompared, removeCompared } from '../indices.ts'
import type { Compared } from '../indices.ts'
import { indexUrl } from '../routes.ts'
import { RANGES, REBASE_LEVEL, rangeStart, rebase } from '../series.ts'
import type { RangeKey } from '../series.ts'
import { nextSort, sortRows } from '../table.ts'
import type { Sort } from '../table.ts'
import { CATEGORICAL } from '../theme.ts'
import { useApi } from '../useApi.ts'

const BENCHMARK = 'MASI'
const SHOW_OPTIONS = ['All', 'Broad', 'Sectors'] as const
type ShowOption = (typeof SHOW_OPTIONS)[number]

type IndexSortKey = 'name' | 'close' | 'day_change' | 'month_return' | 'ytd_return' | 'year_return'

const COLUMNS: Column<IndexSortKey>[] = [
  { key: 'name', label: 'Index', numeric: false },
  { key: 'close', label: 'Close', numeric: true },
  { key: 'day_change', label: 'Day', numeric: true },
  { key: 'month_return', label: '1 month', numeric: true },
  { key: 'ytd_return', label: 'YTD', numeric: true },
  { key: 'year_return', label: '1 year', numeric: true },
]
const TEXT_KEYS: readonly IndexSortKey[] = ['name']
const SEPARATOR = '\n'

export function IndicesPage() {
  const indices = useApi(fetchIndices)
  if (indices.error) {
    return <p className="status">Couldn't load indices ({indices.error}). Is the API running?</p>
  }
  if (indices.data === null) {
    return <p className="status">Loading indices…</p>
  }
  if (indices.data.length === 0) {
    return <p className="status">No index data yet.</p>
  }
  return <IndicesView rows={indices.data} latest={latestDate(indices.data)} />
}

function latestDate(rows: readonly IndexSummary[]): string {
  return rows.map((row) => row.date).reduce((last, date) => (date > last ? date : last))
}

function IndicesView({ rows, latest }: { rows: IndexSummary[]; latest: string }) {
  const [range, setRange] = useState<RangeKey>('1Y')
  const start = rangeStart(latest, range)

  const loadPerformance = useCallback((signal: AbortSignal) => fetchIndexPerformance(start, signal), [start])
  const changes = useApi(loadPerformance)
  const sectors = useMemo(() => (changes.data ?? []).filter((row) => row.group === 'sector'), [changes.data])
  const benchmark = changes.data?.find((row) => row.name === BENCHMARK) ?? null

  return (
    <>
      <div className="page-heading">
        <h1>Indices</h1>
        <p className="muted">Latest bulletin: {formatDate(latest)}</p>
      </div>

      <div className="filter-row">
        <ChipGroup label="Range" options={RANGES} value={range} onChange={setRange} />
      </div>

      <Comparison names={rows.map((row) => row.name)} start={start} />

      {changes.error ? (
        <p className="muted">Couldn't load sector performance ({changes.error}).</p>
      ) : changes.data === null ? (
        <p className="muted">Loading sector performance…</p>
      ) : (
        <PerformanceChart title="Sector performance" rows={sectors} benchmark={benchmark} />
      )}

      <IndexTable rows={rows} />
    </>
  )
}

function Comparison({ names, start }: { names: string[]; start: string | null }) {
  const [compared, setCompared] = useState<Compared[]>(() => initialCompared(names))
  const key = compared.map((item) => item.name).join(SEPARATOR)
  const loadHistory = useCallback(
    (signal: AbortSignal) => (key === '' ? Promise.resolve([]) : fetchIndexHistory(key.split(SEPARATOR), signal)),
    [key],
  )
  const history = useApi(loadHistory)

  const points = useMemo(
    () =>
      rebase(
        compared.map((item) => ({
          key: `slot${item.slot}`,
          points: history.data?.find((entry) => entry.name === item.name)?.points ?? [],
        })),
        start,
      ),
    [compared, history.data, start],
  )
  const series = compared.map((item) => ({ key: `slot${item.slot}`, name: item.name, color: CATEGORICAL[item.slot] }))
  const available = names.filter((name) => !compared.some((item) => item.name === name))

  const controls = (
    <div className="compare-controls">
      {compared.map((item) => (
        <span className="compare-tag" key={item.name}>
          <span className="line-key" style={{ background: CATEGORICAL[item.slot] }} />
          {item.name}
          <button
            type="button"
            className="remove-button"
            aria-label={`Remove ${item.name}`}
            onClick={() => setCompared((current) => removeCompared(current, item.name))}
          >
            ×
          </button>
        </span>
      ))}
      <label className="visually-hidden" htmlFor="add-index">
        Add an index to compare
      </label>
      <select
        id="add-index"
        className="select-input"
        value=""
        disabled={compared.length >= MAX_COMPARED}
        onChange={(event) => {
          const name = event.target.value
          if (name) setCompared((current) => addCompared(current, name))
        }}
      >
        <option value="">{compared.length >= MAX_COMPARED ? `Up to ${MAX_COMPARED} indices` : 'Add an index…'}</option>
        {available.map((name) => (
          <option key={name} value={name}>
            {name}
          </option>
        ))}
      </select>
    </div>
  )

  return (
    <TimeSeriesChart
      title={`Compare indices (rebased to ${REBASE_LEVEL})`}
      points={points}
      series={series}
      formatValue={formatIndex}
      compactAxis={false}
      baseline={compared.length > 0 ? REBASE_LEVEL : undefined}
      controls={controls}
    />
  )
}

function IndexTable({ rows }: { rows: IndexSummary[] }) {
  const navigate = useNavigate()
  const [show, setShow] = useState<ShowOption>('All')
  const [sort, setSort] = useState<Sort<IndexSortKey> | null>(null)
  const shown = useMemo(
    () =>
      sortRows(
        rows.filter((row) => show === 'All' || (show === 'Broad') === (row.group === 'broad')),
        sort,
      ),
    [rows, show, sort],
  )

  return (
    <section className="panel chart-card" aria-label="All indices">
      <header className="chart-header">
        <h2 className="chart-title">All indices</h2>
        <ChipGroup label="Show" options={SHOW_OPTIONS} value={show} onChange={setShow} />
      </header>
      <div className="table-scroll">
        <table className="data-table asset-table">
          <SortHeader
            columns={COLUMNS}
            sort={sort}
            onSort={(key) => setSort((current) => nextSort(current, key, TEXT_KEYS))}
          />
          <tbody>
            {shown.map((row) => (
              <tr key={row.name} className="clickable-row" onClick={() => navigate(indexUrl(row.name))}>
                <td className="text-cell">
                  <Link to={indexUrl(row.name)} className="symbol-link" onClick={(event) => event.stopPropagation()}>
                    {row.name}
                  </Link>
                </td>
                <td>{formatIndex(row.close)}</td>
                {[row.day_change, row.month_return, row.ytd_return, row.year_return].map((value, index) => (
                  <td key={index}>{value === null ? '' : <PctChange value={value} />}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
