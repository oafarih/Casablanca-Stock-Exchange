import { useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Rectangle, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { BarShapeProps } from 'recharts'
import { axisScale } from '../format.ts'
import { ACCENT, AXIS, GRID, TEXT_SECONDARY } from '../theme.ts'

export type RankedRow = {
  key: string
  label: string
  value: number
  title: string
  detail: string
}

export type Reference = {
  value: number
  label: string
}

type Props = {
  title: string
  note: string | null
  rows: RankedRow[]
  formatValue: (value: number) => string
  axisSuffix: string
  labelHeader: string
  valueHeader: string
  emptyText: string
  reference?: Reference | null
  onSelect?: (row: RankedRow) => void
}

const ROW_HEIGHT = 22
const CHART_MARGIN = 32
const RADIUS = 4
const LABEL_WIDTH = 224
const LABEL_GAP = 8
const TICK_STYLE = { fill: TEXT_SECONDARY, fontSize: 12 }

type LabelTickProps = {
  x?: number | string
  y?: number | string
  payload?: { value: string }
}

function LabelTick({ x = 0, y = 0, payload }: LabelTickProps) {
  return (
    <text x={Number(x) - LABEL_GAP} y={y} dy="0.32em" textAnchor="end" {...TICK_STYLE}>
      {payload?.value}
    </text>
  )
}

function DataEndBar(props: BarShapeProps) {
  const negative = props.width < 0
  const x = negative ? props.x + props.width : props.x
  const width = Math.abs(props.width)
  const radius: [number, number, number, number] = negative ? [RADIUS, 0, 0, RADIUS] : [0, RADIUS, RADIUS, 0]
  return <Rectangle x={x} y={props.y} width={width} height={props.height} radius={radius} fill={ACCENT} />
}

export function RankedBarChart({
  title,
  note,
  rows,
  formatValue,
  axisSuffix,
  labelHeader,
  valueHeader,
  emptyText,
  reference = null,
  onSelect,
}: Props) {
  const [showTable, setShowTable] = useState(false)
  const scale = useMemo(() => {
    if (rows.length === 0) return null
    const values = [0, ...rows.map((row) => row.value), ...(reference === null ? [] : [reference.value])]
    return axisScale(Math.min(...values), Math.max(...values), false)
  }, [rows, reference])

  return (
    <section className="panel chart-card" aria-label={title}>
      <header className="chart-header">
        <h2 className="chart-title">{title}</h2>
        {reference !== null && (
          <ul className="legend">
            <li>
              <span className="dash-key" />
              {reference.label}
            </li>
          </ul>
        )}
      </header>
      {note && <p className="muted chart-note">{note}</p>}
      {scale === null ? (
        <p className="muted chart-empty">{emptyText}</p>
      ) : (
        <div className="chart-body" style={{ height: rows.length * ROW_HEIGHT + CHART_MARGIN }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} layout="vertical" barCategoryGap={2} margin={{ top: 0, right: 16, bottom: 0, left: 0 }}>
              <CartesianGrid horizontal={false} stroke={GRID} />
              <XAxis
                type="number"
                domain={[scale.ticks[0], scale.ticks[scale.ticks.length - 1]]}
                ticks={scale.ticks}
                tickFormatter={(value: number) => `${scale.format(value)}${axisSuffix}`}
                tick={TICK_STYLE}
                stroke={AXIS}
                tickLine={false}
              />
              <YAxis
                type="category"
                dataKey="label"
                interval={0}
                tick={LabelTick}
                axisLine={false}
                tickLine={false}
                width={LABEL_WIDTH}
              />
              <ReferenceLine x={0} stroke={AXIS} />
              {reference !== null && (
                <ReferenceLine x={reference.value} stroke={TEXT_SECONDARY} strokeDasharray="4 4" />
              )}
              <Tooltip
                cursor={{ fill: 'rgba(255, 255, 255, 0.04)', stroke: 'none' }}
                isAnimationActive={false}
                content={({ active, payload }) =>
                  active && payload && payload.length > 0 ? (
                    <RankedTooltip row={payload[0].payload as RankedRow} formatValue={formatValue} />
                  ) : null
                }
              />
              <Bar
                dataKey="value"
                isAnimationActive={false}
                shape={DataEndBar}
                cursor={onSelect ? 'pointer' : undefined}
                onClick={onSelect ? (entry) => onSelect(entry.payload as RankedRow) : undefined}
              />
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
                <th scope="col">{labelHeader}</th>
                <th scope="col">{valueHeader}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.key}>
                  <td>{row.title}</td>
                  <td>{formatValue(row.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function RankedTooltip({ row, formatValue }: { row: RankedRow; formatValue: (value: number) => string }) {
  return (
    <div className="tooltip">
      <div className="tooltip-date">{row.title}</div>
      <div className="tooltip-row">
        <strong>{formatValue(row.value)}</strong>
        <span className="muted">{row.detail}</span>
      </div>
    </div>
  )
}
