import { useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Rectangle, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { BarShapeProps } from 'recharts'
import type { PriceBin } from '../api.ts'
import { axisScale, formatIndex, formatMadDetail, formatPrice } from '../format.ts'
import { ACCENT, AXIS, CONTEXT, GRID, TEXT_SECONDARY } from '../theme.ts'

type Props = {
  bins: PriceBin[]
  lastClose: number | null
}

type Row = PriceBin & { label: string; band: string; highlight: boolean }

const ROW_HEIGHT = 18
const CHART_MARGIN = 32
const TICK_STYLE = { fill: TEXT_SECONDARY, fontSize: 12 }

function bandLabel(bin: PriceBin): string {
  return bin.low === bin.high ? formatIndex(bin.low) : `${formatIndex(bin.low)} – ${formatIndex(bin.high)}`
}

function contains(bin: PriceBin, price: number | null, last: boolean): boolean {
  if (price === null) return false
  return price >= bin.low && (price < bin.high || (last && price <= bin.high))
}

export function VolumeProfileChart({ bins, lastClose }: Props) {
  const [showTable, setShowTable] = useState(false)
  const rows = useMemo<Row[]>(
    () =>
      bins
        .map((bin, index) => ({
          ...bin,
          label: formatIndex(bin.low),
          band: bandLabel(bin),
          highlight: contains(bin, lastClose, index === bins.length - 1),
        }))
        .reverse(),
    [bins, lastClose],
  )
  const scale = useMemo(
    () => (rows.length === 0 ? null : axisScale(0, Math.max(...rows.map((row) => row.traded_value)), true)),
    [rows],
  )
  const highlighted = rows.some((row) => row.highlight)

  return (
    <section className="panel chart-card" aria-label="Traded value by price">
      <header className="chart-header">
        <h2 className="chart-title">Traded value by price (MAD)</h2>
        {highlighted && lastClose !== null && (
          <ul className="legend">
            <li>
              <span className="bar-key" style={{ background: ACCENT }} />
              Band with the latest close ({formatPrice(lastClose)})
            </li>
            <li>
              <span className="bar-key" style={{ background: CONTEXT }} />
              Other bands
            </li>
          </ul>
        )}
      </header>
      {scale === null ? (
        <p className="muted chart-empty">No trades in this range.</p>
      ) : (
        <div className="chart-body" style={{ height: rows.length * ROW_HEIGHT + CHART_MARGIN }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} layout="vertical" barCategoryGap={2} margin={{ top: 0, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid horizontal={false} stroke={GRID} />
              <XAxis
                type="number"
                domain={[0, scale.ticks[scale.ticks.length - 1]]}
                ticks={scale.ticks}
                tickFormatter={scale.format}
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
                width={72}
              />
              <Tooltip
                cursor={{ fill: 'rgba(255, 255, 255, 0.04)', stroke: 'none' }}
                isAnimationActive={false}
                content={({ active, payload }) =>
                  active && payload && payload.length > 0 ? <BandTooltip row={payload[0].payload as Row} /> : null
                }
              />
              <Bar
                dataKey="traded_value"
                radius={[0, 4, 4, 0]}
                isAnimationActive={false}
                shape={(props: BarShapeProps) => (
                  <Rectangle {...props} fill={(props.payload as Row).highlight ? ACCENT : CONTEXT} />
                )}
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
                <th scope="col">Price band (MAD)</th>
                <th scope="col">Traded value</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.label}>
                  <td>
                    {row.band}
                    {row.highlight && <span className="muted"> (latest close)</span>}
                  </td>
                  <td>{formatMadDetail(row.traded_value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function BandTooltip({ row }: { row: Row }) {
  return (
    <div className="tooltip">
      <div className="tooltip-date">{row.band} MAD</div>
      <div className="tooltip-row">
        <strong>{formatMadDetail(row.traded_value)}</strong>
        <span className="muted">traded</span>
      </div>
      {row.highlight && <div className="muted">Includes the latest close</div>}
    </div>
  )
}
