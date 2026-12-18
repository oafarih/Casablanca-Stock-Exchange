import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { AssetSummary, MarketActivityDay } from '../api.ts'
import { topMovers } from '../assetList.ts'
import { formatCount, formatMad } from '../format.ts'
import { assetUrl } from '../routes.ts'
import { PctChange } from './PctChange.tsx'

const COUNT = 5

type Props = {
  assets: readonly AssetSummary[]
  latest: MarketActivityDay | null
}

export function MoversPanel({ assets, latest }: Props) {
  const movers = topMovers(assets, COUNT)
  return (
    <section className="panel chart-card" aria-label="Latest session">
      <header className="chart-header">
        <h2 className="chart-title">Latest session</h2>
        {latest !== null && (
          <p className="muted breadth-line">
            <span className="delta-up">{formatCount(latest.advancers)} up</span> ·{' '}
            <span className="delta-down">{formatCount(latest.decliners)} down</span> ·{' '}
            {formatCount(latest.unchanged)} unchanged
          </p>
        )}
      </header>
      <div className="movers-grid">
        <MoverList
          title="Top gainers"
          rows={movers.gainers}
          empty="No stock rose."
          value={(asset) => <PctChange value={asset.pct_change ?? 0} />}
        />
        <MoverList
          title="Top losers"
          rows={movers.losers}
          empty="No stock fell."
          value={(asset) => <PctChange value={asset.pct_change ?? 0} />}
        />
        <MoverList
          title="Most traded"
          rows={movers.mostTraded}
          empty="Nothing traded."
          value={(asset) => formatMad(asset.traded_value ?? 0)}
        />
      </div>
    </section>
  )
}

type ListProps = {
  title: string
  rows: AssetSummary[]
  empty: string
  value: (asset: AssetSummary) => ReactNode
}

function MoverList({ title, rows, empty, value }: ListProps) {
  return (
    <div className="mover-list">
      <h3 className="mover-title">{title}</h3>
      {rows.length === 0 ? (
        <p className="muted">{empty}</p>
      ) : (
        <table className="data-table">
          <tbody>
            {rows.map((asset) => (
              <tr key={asset.symbol}>
                <td className="text-cell">
                  <Link to={assetUrl(asset.symbol)} className="symbol-link">
                    {asset.symbol}
                  </Link>{' '}
                  <span className="muted mover-name">{asset.name}</span>
                </td>
                <td>{value(asset)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
