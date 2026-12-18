import type { AssetSummary } from './api.ts'

export type AssetSortKey = 'symbol' | 'name' | 'sector' | 'close' | 'pct_change' | 'market_cap' | 'traded_value'

export const ASSET_TEXT_KEYS: readonly AssetSortKey[] = ['symbol', 'name', 'sector']

export function filterAssets(assets: readonly AssetSummary[], query: string, listedOnly: boolean): AssetSummary[] {
  const needle = query.trim().toLowerCase()
  return assets.filter(
    (asset) =>
      (!listedOnly || asset.listed) &&
      (needle === '' ||
        [asset.symbol, asset.name, asset.sector ?? ''].some((text) => text.toLowerCase().includes(needle))),
  )
}

export type Movers = {
  gainers: AssetSummary[]
  losers: AssetSummary[]
  mostTraded: AssetSummary[]
}

export function topMovers(assets: readonly AssetSummary[], count: number): Movers {
  const listed = assets.filter((asset) => asset.listed)
  const changed = listed.filter((asset): asset is AssetSummary & { pct_change: number } => asset.pct_change !== null)
  return {
    gainers: changed
      .filter((asset) => asset.pct_change > 0)
      .sort((left, right) => right.pct_change - left.pct_change)
      .slice(0, count),
    losers: changed
      .filter((asset) => asset.pct_change < 0)
      .sort((left, right) => left.pct_change - right.pct_change)
      .slice(0, count),
    mostTraded: listed
      .filter((asset) => (asset.traded_value ?? 0) > 0)
      .sort((left, right) => (right.traded_value ?? 0) - (left.traded_value ?? 0))
      .slice(0, count),
  }
}
