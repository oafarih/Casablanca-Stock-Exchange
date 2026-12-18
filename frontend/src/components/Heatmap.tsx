import { Fragment, useState } from 'react'
import type { CSSProperties, ReactNode } from 'react'
import type { SectorGrid } from '../api.ts'
import { formatDate, formatShortDate } from '../format.ts'

export type ColorScale = {
  colors: string[]
  low: string
  high: string
}

type Props = {
  title: string
  note: string
  grid: SectorGrid
  colorFor: (value: number) => string
  formatValue: (value: number) => string
  scale: ColorScale
  controls?: ReactNode
}

type Cell = { row: number; column: number }

const DATE_LABELS = 6

function labelColumns(count: number): Set<number> {
  const step = Math.max(1, Math.ceil(count / DATE_LABELS))
  const columns = new Set<number>()
  for (let column = count - 1; column >= 0; column -= step) columns.add(column)
  return columns
}

export function Heatmap({ title, note, grid, colorFor, formatValue, scale, controls }: Props) {
  const [hovered, setHovered] = useState<Cell | null>(null)
  const [showTable, setShowTable] = useState(false)
  const columns = grid.dates.length
  const labelled = labelColumns(columns)
  const readout = (() => {
    if (hovered === null) return 'Point at a cell to read its value.'
    const row = grid.rows[hovered.row]
    const value = row.values[hovered.column]
    return `${row.sector} · ${formatDate(grid.dates[hovered.column])} · ${value === null ? 'no data' : formatValue(value)}`
  })()

  return (
    <section className="panel chart-card" aria-label={title}>
      <header className="chart-header">
        <h2 className="chart-title">{title}</h2>
        <div className="scale-legend" aria-label={`Color scale from ${scale.low} to ${scale.high}`}>
          <span>{scale.low}</span>
          <span className="scale-bar" style={{ background: `linear-gradient(90deg, ${scale.colors.join(', ')})` }} />
          <span>{scale.high}</span>
        </div>
      </header>
      <p className="muted chart-note">{note}</p>
      {controls}
      {grid.rows.length === 0 ? (
        <p className="muted chart-empty">No sector data yet.</p>
      ) : (
        <>
          <p className="heat-readout" aria-live="polite">
            {readout}
          </p>
          <div className="heatmap-scroll">
            <div
              className="heatmap"
              style={{ '--columns': columns } as CSSProperties}
              onMouseLeave={() => setHovered(null)}
            >
              {grid.rows.map((row, rowIndex) => {
                const latest = row.values[columns - 1]
                return (
                  <Fragment key={row.sector}>
                    <span className="heat-label" title={row.sector}>
                      {row.sector}
                    </span>
                    {row.values.map((value, column) => (
                      <span
                        key={grid.dates[column]}
                        className={value === null ? 'heat-cell heat-empty' : 'heat-cell'}
                        style={value === null ? undefined : { background: colorFor(value) }}
                        data-active={hovered?.row === rowIndex && hovered.column === column ? 'true' : undefined}
                        onMouseEnter={() => setHovered({ row: rowIndex, column })}
                      />
                    ))}
                    <span className="heat-latest">{latest === null ? '' : formatValue(latest)}</span>
                  </Fragment>
                )
              })}
              <span />
              {grid.dates.map((date, column) => (
                <span key={date} className="heat-date">
                  {labelled.has(column) ? formatShortDate(date) : ''}
                </span>
              ))}
              <span className="heat-date heat-date-latest">Latest</span>
            </div>
          </div>
        </>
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
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Sector</th>
                {grid.dates.map((date) => (
                  <th scope="col" key={date}>
                    {formatShortDate(date)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {grid.rows.map((row) => (
                <tr key={row.sector}>
                  <td className="text-cell">{row.sector}</td>
                  {row.values.map((value, column) => (
                    <td key={grid.dates[column]}>{value === null ? '' : formatValue(value)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
