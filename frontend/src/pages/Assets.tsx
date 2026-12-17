import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { fetchAssets } from '../api.ts'
import type { AssetSummary } from '../api.ts'
import { filterAssets, nextSort, sortAssets } from '../assetList.ts'
import type { Sort, SortKey } from '../assetList.ts'
import { ChipGroup } from '../components/ChipGroup.tsx'
import { PctChange } from '../components/PctChange.tsx'
import { formatDate, formatIndex, formatMad } from '../format.ts'
import { assetUrl } from '../routes.ts'
import { useApi } from '../useApi.ts'

const SHOW_OPTIONS = ['Listed', 'All'] as const
type ShowOption = (typeof SHOW_OPTIONS)[number]

const COLUMNS: { key: SortKey; label: string; numeric: boolean }[] = [
  { key: 'symbol', label: 'Symbol', numeric: false },
  { key: 'name', label: 'Name', numeric: false },
  { key: 'sector', label: 'Sector', numeric: false },
  { key: 'close', label: 'Close (MAD)', numeric: true },
  { key: 'pct_change', label: 'Day change', numeric: true },
  { key: 'market_cap', label: 'Market cap', numeric: true },
  { key: 'traded_value', label: 'Traded value', numeric: true },
]

export function AssetsPage() {
  const assets = useApi(fetchAssets)
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [show, setShow] = useState<ShowOption>('Listed')
  const [sort, setSort] = useState<Sort>({ key: 'market_cap', direction: 'descending' })

  const rows = useMemo(
    () => sortAssets(filterAssets(assets.data ?? [], query, show === 'Listed'), sort),
    [assets.data, query, show, sort],
  )

  if (assets.error) {
    return <p className="status">Couldn't load assets ({assets.error}). Is the API running?</p>
  }
  if (assets.data === null) {
    return <p className="status">Loading assets…</p>
  }

  const listed = assets.data.filter((asset) => asset.listed)
  const latest = listed[0]?.date ?? null

  return (
    <>
      <div className="page-heading">
        <h1>Assets</h1>
        <p className="muted">
          {listed.length} listed in the latest bulletin{latest === null ? '' : ` (${formatDate(latest)})`}
        </p>
      </div>

      <div className="filter-row">
        <label className="search">
          <span className="chip-group-label">Search</span>
          <input
            type="search"
            className="text-input"
            placeholder="Symbol, name or sector"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <ChipGroup label="Show" options={SHOW_OPTIONS} value={show} onChange={setShow} />
      </div>

      <section className="panel" aria-label="Asset list">
        {rows.length === 0 ? (
          <p className="muted">No assets match.</p>
        ) : (
          <div className="table-scroll">
            <table className="data-table asset-table">
              <thead>
                <tr>
                  {COLUMNS.map((column) => (
                    <th
                      scope="col"
                      key={column.key}
                      aria-sort={sort.key === column.key ? sort.direction : undefined}
                      className={column.numeric ? undefined : 'text-cell'}
                    >
                      <button
                        type="button"
                        className="sort-button"
                        onClick={() => setSort((current) => nextSort(current, column.key))}
                      >
                        {column.label}
                        <span aria-hidden="true" className="sort-mark">
                          {sort.key === column.key ? (sort.direction === 'ascending' ? '↑' : '↓') : ''}
                        </span>
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((asset) => (
                  <AssetRow key={asset.symbol} asset={asset} onOpen={() => navigate(assetUrl(asset.symbol))} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  )
}

function AssetRow({ asset, onOpen }: { asset: AssetSummary; onOpen: () => void }) {
  return (
    <tr className="clickable-row" onClick={onOpen}>
      <td className="text-cell">
        <Link to={assetUrl(asset.symbol)} className="symbol-link" onClick={(event) => event.stopPropagation()}>
          {asset.symbol}
        </Link>
      </td>
      <td className="text-cell">
        {asset.name}
        {!asset.listed && <span className="muted"> · last seen {formatDate(asset.date)}</span>}
      </td>
      <td className="text-cell muted">{asset.sector ?? ''}</td>
      <td>{asset.close === null ? '' : formatIndex(asset.close)}</td>
      <td>{asset.pct_change === null ? '' : <PctChange value={asset.pct_change} />}</td>
      <td>{asset.market_cap === null ? '' : formatMad(asset.market_cap)}</td>
      <td>{asset.traded_value === null ? '' : formatMad(asset.traded_value)}</td>
    </tr>
  )
}
