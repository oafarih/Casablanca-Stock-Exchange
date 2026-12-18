import { useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { SeriesPoint } from '../series.ts'
import { axisScale, daysBetween, formatAxisDate, formatDate, formatShortDate } from '../format.ts'
import { AXIS, GRID, SURFACE, TEXT_SECONDARY } from '../theme.ts'

export type Series = {
  key: string
  name: string
  color: string
  area?: boolean
}

type Props = {
  title: string
  note?: string
  points: readonly SeriesPoint[]
  series: Series[]
  formatValue: (value: number) => string
  compactAxis: boolean
  baseline?: number
  controls?: ReactNode
}

function numberAt(point: SeriesPoint, key: string): number | null {
  const value = point[key]
  return typeof value === 'number' ? value : null
}

const HEIGHT = 300
const SHORT_SPAN_DAYS = 130
const TICK_STYLE = { fill: TEXT_SECONDARY, fontSize: 12 }

export function TimeSeriesChart({ title, note, points, series, formatValue, compactAxis, baseline, controls }: Props) {
  const [showTable, setShowTable] = useState(false)
  const scale = useMemo(() => {
    const values = points.flatMap((point) =>
      series.map((item) => numberAt(point, item.key)).filter((value): value is number => value !== null),
    )
    if (values.length === 0) return null
    if (baseline !== undefined) values.push(baseline)
    return axisScale(Math.min(...values), Math.max(...values), compactAxis)
  }, [points, series, compactAxis, baseline])
  const shortSpan = points.length === 0 || daysBetween(points[0].date, points[points.length - 1].date) <= SHORT_SPAN_DAYS
  const dateTick = shortSpan ? formatShortDate : formatAxisDate

  return (
    <section className="panel chart-card" aria-label={title}>
      <header className="chart-header">
        <h2 className="chart-title">{title}</h2>
        {series.length > 1 && controls === undefined && <Legend series={series} />}
      </header>
      {note && <p className="muted chart-note">{note}</p>}
      {controls}
      {scale === null ? (
        <p className="muted chart-empty">No data in this range.</p>
      ) : (
        <div className="chart-body" style={{ height: HEIGHT }}>
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={[...points]} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke={GRID} />
              <XAxis
                dataKey="date"
                tickFormatter={dateTick}
                tick={TICK_STYLE}
                stroke={AXIS}
                tickLine={false}
                minTickGap={48}
              />
              <YAxis
                domain={[scale.ticks[0], scale.ticks[scale.ticks.length - 1]]}
                ticks={scale.ticks}
                tickFormatter={scale.format}
                tick={TICK_STYLE}
                axisLine={false}
                tickLine={false}
                width={56}
              />
              {baseline !== undefined && <ReferenceLine y={baseline} stroke={AXIS} strokeDasharray="4 4" />}
              <Tooltip
                cursor={{ stroke: AXIS, strokeWidth: 1 }}
                isAnimationActive={false}
                content={({ active, payload, label }) =>
                  active && payload && payload.length > 0 ? (
                    <ChartTooltip
                      date={String(label)}
                      point={payload[0].payload as SeriesPoint}
                      series={series}
                      formatValue={formatValue}
                    />
                  ) : null
                }
              />
              {series.map((item) =>
                item.area ? (
                  <Area
                    key={item.key}
                    type="linear"
                    dataKey={item.key}
                    name={item.name}
                    stroke={item.color}
                    strokeWidth={2}
                    fill={item.color}
                    fillOpacity={0.1}
                    baseValue="dataMin"
                    dot={false}
                    activeDot={{ r: 4, stroke: SURFACE, strokeWidth: 2 }}
                    isAnimationActive={false}
                  />
                ) : (
                  <Line
                    key={item.key}
                    type="linear"
                    dataKey={item.key}
                    name={item.name}
                    stroke={item.color}
                    strokeWidth={2}
                    dot={false}
                    connectNulls
                    activeDot={{ r: 4, stroke: SURFACE, strokeWidth: 2 }}
                    isAnimationActive={false}
                  />
                ),
              )}
            </ComposedChart>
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
      {showTable && <DataTable points={points} series={series} formatValue={formatValue} />}
    </section>
  )
}

function Legend({ series }: { series: Series[] }) {
  return (
    <ul className="legend">
      {series.map((item) => (
        <li key={item.key}>
          <span className="line-key" style={{ background: item.color }} />
          {item.name}
        </li>
      ))}
    </ul>
  )
}

type TooltipProps = {
  date: string
  point: SeriesPoint
  series: Series[]
  formatValue: (value: number) => string
}

function ChartTooltip({ date, point, series, formatValue }: TooltipProps) {
  return (
    <div className="tooltip">
      <div className="tooltip-date">{formatDate(date)}</div>
      {series.map((item) => {
        const value = numberAt(point, item.key)
        if (value === null) return null
        return (
          <div className="tooltip-row" key={item.key}>
            <span className="line-key" style={{ background: item.color }} />
            <strong>{formatValue(value)}</strong>
            <span className="muted">{item.name}</span>
          </div>
        )
      })}
    </div>
  )
}

function DataTable({
  points,
  series,
  formatValue,
}: Omit<TooltipProps, 'date' | 'point'> & { points: readonly SeriesPoint[] }) {
  return (
    <div className="table-wrap">
      <table className="data-table">
        <thead>
          <tr>
            <th scope="col">Date</th>
            {series.map((item) => (
              <th scope="col" key={item.key}>
                {item.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {[...points].reverse().map((point) => (
            <tr key={point.date}>
              <td>{formatDate(point.date)}</td>
              {series.map((item) => {
                const value = numberAt(point, item.key)
                return <td key={item.key}>{value === null ? '' : formatValue(value)}</td>
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
