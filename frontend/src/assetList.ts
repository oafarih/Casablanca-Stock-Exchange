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
