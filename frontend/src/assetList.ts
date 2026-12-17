import type { AssetSummary } from './api.ts'

export type SortKey = 'symbol' | 'name' | 'sector' | 'close' | 'pct_change' | 'market_cap' | 'traded_value'
export type SortDirection = 'ascending' | 'descending'
export type Sort = { key: SortKey; direction: SortDirection }

export const TEXT_KEYS: readonly SortKey[] = ['symbol', 'name', 'sector']

export function filterAssets(assets: readonly AssetSummary[], query: string, listedOnly: boolean): AssetSummary[] {
  const needle = query.trim().toLowerCase()
  return assets.filter(
    (asset) =>
      (!listedOnly || asset.listed) &&
      (needle === '' ||
        [asset.symbol, asset.name, asset.sector ?? ''].some((text) => text.toLowerCase().includes(needle))),
  )
}

export function sortAssets(assets: readonly AssetSummary[], sort: Sort): AssetSummary[] {
  const sign = sort.direction === 'ascending' ? 1 : -1
  return [...assets].sort((left, right) => {
    const a = left[sort.key]
    const b = right[sort.key]
    if (a === null || b === null) return a === b ? 0 : a === null ? 1 : -1
    if (typeof a === 'string' && typeof b === 'string') return sign * a.localeCompare(b)
    return sign * ((a as number) - (b as number))
  })
}

export function nextSort(current: Sort, key: SortKey): Sort {
  if (current.key === key) {
    return { key, direction: current.direction === 'ascending' ? 'descending' : 'ascending' }
  }
  return { key, direction: TEXT_KEYS.includes(key) ? 'ascending' : 'descending' }
}
