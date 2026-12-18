import { describe, expect, it } from 'vitest'
import type { AssetSummary } from './api.ts'
import { filterAssets, topMovers } from './assetList.ts'

const asset = (symbol: string, name: string, sector: string | null, listed = true): AssetSummary => ({
  symbol,
  name,
  sector,
  date: '2026-12-17',
  close: 1,
  pct_change: 0,
  market_cap: 1,
  traded_value: 0,
  listed,
})

const assets = [
  asset('ATW', 'ATTIJARIWAFA BANK', 'Banks'),
  asset('IAM', 'ITISSALAT AL-MAGHRIB', 'Telecoms'),
  asset('OLD', 'OLD CO', null, false),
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

describe('topMovers', () => {
  const mover = (symbol: string, pct_change: number | null, traded_value: number, listed = true): AssetSummary => ({
    ...asset(symbol, symbol, null, listed),
    pct_change,
    traded_value,
  })

  it('ranks listed gainers, losers and the most traded', () => {
    const movers = topMovers(
      [
        mover('A', 3, 10),
        mover('B', -1, 50),
        mover('C', 5, 0),
        mover('D', -4, 20),
        mover('E', 0, 30),
        mover('F', 9, 99, false),
        mover('G', null, 5),
      ],
      2,
    )
    expect(movers.gainers.map((row) => row.symbol)).toEqual(['C', 'A'])
    expect(movers.losers.map((row) => row.symbol)).toEqual(['D', 'B'])
    expect(movers.mostTraded.map((row) => row.symbol)).toEqual(['B', 'E'])
  })
})
