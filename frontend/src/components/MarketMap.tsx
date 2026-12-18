import { useMemo, useState } from 'react'
import { ResponsiveContainer, Tooltip, Treemap } from 'recharts'
import type { TreemapNode } from 'recharts'
import type { AssetSummary } from '../api.ts'
import { divergingColor, readableText } from '../colors.ts'
import { formatMad, formatShare, formatSignedPct } from '../format.ts'
import { DIVERGING, SURFACE } from '../theme.ts'

type Props = {
  assets: readonly AssetSummary[]
  onSelect: (symbol: string) => void
}

type Tile = {
  name: string
  value: number
  change: number | null
  title: string
  weight: number
}

const HEIGHT = 420
const CHANGE_LIMIT = 3
const GAP = 2
const LABEL_MIN_WIDTH = 34
const LABEL_MIN_HEIGHT = 18
const CHANGE_MIN_HEIGHT = 36
const PADDING = 6

function tileColor(change: number | null): string {
  return change === null ? DIVERGING.middle : divergingColor(change, CHANGE_LIMIT)
}

function TileShape(node: TreemapNode) {
  if (node.depth !== 1) return <g />
  const tile = node as TreemapNode & Tile
  const fill = tileColor(tile.change)
  const ink = readableText(fill)
  const showLabel = node.width >= LABEL_MIN_WIDTH && node.height >= LABEL_MIN_HEIGHT
  const showChange = showLabel && node.height >= CHANGE_MIN_HEIGHT && tile.change !== null
  return (
    <g>
      <rect x={node.x} y={node.y} width={node.width} height={node.height} rx={3} fill={fill} stroke={SURFACE} strokeWidth={GAP} />
      {showLabel && (
        <text x={node.x + PADDING} y={node.y + PADDING + 11} fill={ink} fontSize={12} fontWeight={600}>
          {tile.name}
        </text>
      )}
      {showChange && (
        <text x={node.x + PADDING} y={node.y + PADDING + 27} fill={ink} fontSize={12}>
          {formatSignedPct(tile.change as number)}
        </text>
      )}
    </g>
  )
}

export function MarketMap({ assets, onSelect }: Props) {
  const [showTable, setShowTable] = useState(false)
  const tiles = useMemo<Tile[]>(() => {
    const listed = assets.filter((asset) => asset.listed && (asset.market_cap ?? 0) > 0)
    const total = listed.reduce((sum, asset) => sum + (asset.market_cap ?? 0), 0)
    return listed
      .map((asset) => ({
        name: asset.symbol,
        value: asset.market_cap ?? 0,
        change: asset.pct_change,
        title: asset.name,
        weight: ((asset.market_cap ?? 0) / total) * 100,
      }))
      .sort((left, right) => right.value - left.value)
  }, [assets])
  const title = 'Market map'

  return (
    <section className="panel chart-card" aria-label={title}>
      <header className="chart-header">
        <h2 className="chart-title">{title}</h2>
        <div className="scale-legend" aria-label={`Day change color scale from −${CHANGE_LIMIT}% to +${CHANGE_LIMIT}%`}>
          <span>−{CHANGE_LIMIT}%</span>
          <span
            className="scale-bar"
            style={{ background: `linear-gradient(90deg, ${DIVERGING.negative}, ${DIVERGING.middle}, ${DIVERGING.positive})` }}
          />
          <span>+{CHANGE_LIMIT}%</span>
        </div>
      </header>
      <p className="muted chart-note">
        Each tile is a listed stock sized by market capitalization and colored by its change in the latest session.
        Click a tile to open the stock.
      </p>
      {tiles.length === 0 ? (
        <p className="muted chart-empty">No listed stocks in the latest bulletin.</p>
      ) : (
        <div className="chart-body" style={{ height: HEIGHT }}>
          <ResponsiveContainer width="100%" height="100%">
            <Treemap
              data={tiles}
              dataKey="value"
              nameKey="name"
              content={TileShape}
              isAnimationActive={false}
              onClick={(node) => onSelect(String(node.name))}
              style={{ cursor: 'pointer' }}
            >
              <Tooltip
                isAnimationActive={false}
                content={({ active, payload }) => {
                  const tile = active ? (payload?.[0]?.payload as Tile | undefined) : undefined
                  return tile ? <TileTooltip tile={tile} /> : null
                }}
              />
            </Treemap>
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
                <th scope="col">Stock</th>
                <th scope="col">Market cap</th>
                <th scope="col">Share of market</th>
                <th scope="col">Day change</th>
              </tr>
            </thead>
            <tbody>
              {tiles.map((tile) => (
                <tr key={tile.name}>
                  <td className="text-cell">
                    {tile.name} · {tile.title}
                  </td>
                  <td>{formatMad(tile.value)}</td>
                  <td>{formatShare(tile.weight)}</td>
                  <td>{tile.change === null ? '' : formatSignedPct(tile.change)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function TileTooltip({ tile }: { tile: Tile }) {
  return (
    <div className="tooltip">
      <div className="tooltip-date">
        {tile.name} · {tile.title}
      </div>
      <div className="tooltip-row">
        <strong>{tile.change === null ? 'No change' : formatSignedPct(tile.change)}</strong>
        <span className="muted">day change</span>
      </div>
      <div className="tooltip-row">
        <strong>{formatMad(tile.value)}</strong>
        <span className="muted">{formatShare(tile.weight)} of the market</span>
      </div>
    </div>
  )
}
