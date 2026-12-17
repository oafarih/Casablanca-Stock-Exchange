import { describe, expect, it } from 'vitest'
import type { AssetSummary } from './api.ts'
import { filterAssets, nextSort, sortAssets } from './assetList.ts'

const asset = (symbol: string, name: string, sector: string | null, marketCap: number | null, listed = true): AssetSummary => ({
  symbol,
  name,
  sector,
  date: '2026-12-17',
  close: 1,
  pct_change: 0,
  market_cap: marketCap,
  traded_value: 0,
  listed,
})

const assets = [
  asset('ATW', 'ATTIJARIWAFA BANK', 'Banks', 100),
  asset('IAM', 'ITISSALAT AL-MAGHRIB', 'Telecoms', 300),
  asset('OLD', 'OLD CO', null, null, false),
]

describe('filterAssets', () => {
  it('matches symbol, name or sector without case', () => {
    expect(filterAssets(assets, 'bank', false).map((row) => row.symbol)).toEqual(['ATW'])
    expect(filterAssets(assets, ' iam ', false).map((row) => row.symbol)).toEqual(['IAM'])
    expect(filterAssets(assets, 'telecoms', false).map((row) => row.symbol)).toEqual(['IAM'])
  })

  it('hides assets missing from the latest bulletin when asked', () => {
    expect(filterAssets(assets, '', true).map((row) => row.symbol)).toEqual(['ATW', 'IAM'])
    expect(filterAssets(assets, '', false)).toHaveLength(3)
  })
})

describe('sortAssets', () => {
  it('sorts numbers and keeps empty values last either way', () => {
    const descending = sortAssets(assets, { key: 'market_cap', direction: 'descending' })
    expect(descending.map((row) => row.symbol)).toEqual(['IAM', 'ATW', 'OLD'])
    const ascending = sortAssets(assets, { key: 'market_cap', direction: 'ascending' })
    expect(ascending.map((row) => row.symbol)).toEqual(['ATW', 'IAM', 'OLD'])
  })

  it('sorts text alphabetically', () => {
    const sorted = sortAssets(assets, { key: 'name', direction: 'descending' })
    expect(sorted.map((row) => row.symbol)).toEqual(['OLD', 'IAM', 'ATW'])
  })
})

describe('nextSort', () => {
  it('flips the direction on the same column', () => {
    expect(nextSort({ key: 'market_cap', direction: 'descending' }, 'market_cap')).toEqual({
      key: 'market_cap',
      direction: 'ascending',
    })
  })

  it('starts text columns A to Z and number columns largest first', () => {
    expect(nextSort({ key: 'market_cap', direction: 'descending' }, 'name').direction).toBe('ascending')
    expect(nextSort({ key: 'name', direction: 'ascending' }, 'close').direction).toBe('descending')
  })
})
