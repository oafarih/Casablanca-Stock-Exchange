import { useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Rectangle, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { BarShapeProps } from 'recharts'
import type { IndexPerformance } from '../api.ts'
import { axisScale, formatDate, formatSignedPct } from '../format.ts'
import { shortIndexName } from '../indices.ts'
import { ACCENT, AXIS, GRID, TEXT_SECONDARY } from '../theme.ts'

type Props = {
  title: string
  rows: IndexPerformance[]
  benchmark: IndexPerformance | null
}

type Row = IndexPerformance & { label: string; value: number }

const ROW_HEIGHT = 22
const CHART_MARGIN = 32
const RADIUS = 4
const TICK_STYLE = { fill: TEXT_SECONDARY, fontSize: 12 }

function DataEndBar(props: BarShapeProps) {
  const negative = props.width < 0
  const x = negative ? props.x + props.width : props.x
  const width = Math.abs(props.width)
  const radius: [number, number, number, number] = negative ? [RADIUS, 0, 0, RADIUS] : [0, RADIUS, RADIUS, 0]
  return <Rectangle x={x} y={props.y} width={width} height={props.height} radius={radius} fill={ACCENT} />
}

export function PerformanceChart({ title, rows, benchmark }: Props) {
  const [showTable, setShowTable] = useState(false)
  const data = useMemo<Row[]>(
    () =>
      rows
        .filter((row): row is IndexPerformance & { pct_change: number } => row.pct_change !== null)
        .map((row) => ({ ...row, label: shortIndexName(row.name), value: row.pct_change }))
        .sort((left, right) => right.value - left.value),
    [rows],
  )
  const benchmarkValue = benchmark?.pct_change ?? null
  const scale = useMemo(() => {
    if (data.length === 0) return null
    const values = [0, ...data.map((row) => row.value), ...(benchmarkValue === null ? [] : [benchmarkValue])]
    return axisScale(Math.min(...values), Math.max(...values), false)
  }, [data, benchmarkValue])
  const period = data.length === 0 ? null : `${formatDate(data[0].start_date)} to ${formatDate(data[0].end_date)}`

  return (
    <section className="panel chart-card" aria-label={title}>
      <header className="chart-header">
        <h2 className="chart-title">{title}</h2>
        {benchmarkValue !== null && (
          <ul className="legend">
            <li>
              <span className="dash-key" />
              MASI {formatSignedPct(benchmarkValue)}
            </li>
          </ul>
        )}
      </header>
      {period && <p className="muted chart-note">Change in close from {period}</p>}
      {scale === null ? (
        <p className="muted chart-empty">No index data in this range.</p>
      ) : (
        <div className="chart-body" style={{ height: data.length * ROW_HEIGHT + CHART_MARGIN }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} layout="vertical" barCategoryGap={2} margin={{ top: 0, right: 16, bottom: 0, left: 0 }}>
              <CartesianGrid horizontal={false} stroke={GRID} />
              <XAxis
                type="number"
                domain={[scale.ticks[0], scale.ticks[scale.ticks.length - 1]]}
                ticks={scale.ticks}
                tickFormatter={(value: number) => `${scale.format(value)}%`}
                tick={TICK_STYLE}
                stroke={AXIS}
                tickLine={false}
              />
              <YAxis
                type="category"
                dataKey="label"
                interval={0}
                tick={TICK_STYLE}
                axisLine={false}
                tickLine={false}
                width={208}
              />
              <ReferenceLine x={0} stroke={AXIS} />
              {benchmarkValue !== null && (
                <ReferenceLine x={benchmarkValue} stroke={TEXT_SECONDARY} strokeDasharray="4 4" />
              )}
              <Tooltip
                cursor={{ fill: 'rgba(255, 255, 255, 0.04)', stroke: 'none' }}
                isAnimationActive={false}
                content={({ active, payload }) =>
                  active && payload && payload.length > 0 ? <PerformanceTooltip row={payload[0].payload as Row} /> : null
                }
              />
              <Bar dataKey="value" isAnimationActive={false} shape={DataEndBar} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
      <button
        type="button"
        className="link-button"
        aria-expanded={showTable}
        onClick={() => setShowTable((shown) => !shown)}
      >
        {showTable ? 'Hide table' : 'Show table'}
      </button>
      {showTable && (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Index</th>
                <th scope="col">Change</th>
              </tr>
            </thead>
            <tbody>
              {data.map((row) => (
                <tr key={row.name}>
                  <td>{row.name}</td>
                  <td>{formatSignedPct(row.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function PerformanceTooltip({ row }: { row: Row }) {
  return (
    <div className="tooltip">
      <div className="tooltip-date">{row.name}</div>
      <div className="tooltip-row">
        <strong>{formatSignedPct(row.value)}</strong>
        <span className="muted">
          {formatDate(row.start_date)} to {formatDate(row.end_date)}
        </span>
      </div>
    </div>
  )
}
