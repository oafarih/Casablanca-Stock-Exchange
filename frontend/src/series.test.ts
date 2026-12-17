import { describe, expect, it } from 'vitest'
import type { MarketDay } from './api.ts'
import { buildSeries, movingAverage, rangeStart, rebase, stepDay } from './series.ts'

const day = (date: string, masi: number | null, market_cap: number | null): MarketDay => ({
  date,
  masi,
  market_cap,
  volume: null,
})

describe('rangeStart', () => {
  it('returns null for All', () => {
    expect(rangeStart('2026-12-17', 'All')).toBeNull()
  })

  it('starts on the first of January for YTD', () => {
    expect(rangeStart('2026-12-17', 'YTD')).toBe('2026-01-01')
  })

  it('counts calendar days back from the last date', () => {
    expect(rangeStart('2026-12-17', '1M')).toBe('2026-11-17')
    expect(rangeStart('2026-03-01', '1Y')).toBe('2025-03-01')
  })
})

describe('movingAverage', () => {
  it('averages over what is available until the window fills', () => {
    expect(movingAverage([2, 4, 6, 8], 3)).toEqual([2, 3, 4, 6])
  })

  it('returns an empty list for no values', () => {
    expect(movingAverage([], 5)).toEqual([])
  })
})

describe('buildSeries', () => {
  const rows = [
    day('2026-01-02', 10, null),
    day('2026-01-05', 20, 100),
    day('2026-01-06', null, 200),
    day('2026-01-07', 40, 300),
  ]

  it('skips days without a value and averages before cutting the range', () => {
    expect(buildSeries(rows, 'masi', 2, '2026-01-05')).toEqual([
      { date: '2026-01-05', value: 20, average: 15 },
      { date: '2026-01-07', value: 40, average: 30 },
    ])
  })

  it('leaves the average empty without a window', () => {
    expect(buildSeries(rows, 'market_cap', null, null)).toEqual([
      { date: '2026-01-05', value: 100, average: null },
      { date: '2026-01-06', value: 200, average: null },
      { date: '2026-01-07', value: 300, average: null },
    ])
  })
})

describe('stepDay', () => {
  const days = ['2026-01-02', '2026-01-05', '2026-01-07']

  it('moves to the next or previous known day', () => {
    expect(stepDay(days, '2026-01-05', 1)).toBe('2026-01-07')
    expect(stepDay(days, '2026-01-05', -1)).toBe('2026-01-02')
    expect(stepDay(days, '2026-01-06', -1)).toBe('2026-01-05')
  })

  it('returns null past either end', () => {
    expect(stepDay(days, '2026-01-07', 1)).toBeNull()
    expect(stepDay(days, '2026-01-02', -1)).toBeNull()
  })
})

describe('rebase', () => {
  it('starts every series at 100 on its first day in the range', () => {
    const rows = rebase(
      [
        { key: 'a', points: [{ date: '2026-01-01', close: 50 }, { date: '2026-01-02', close: 55 }, { date: '2026-01-05', close: 60 }] },
        { key: 'b', points: [{ date: '2026-01-02', close: 200 }, { date: '2026-01-05', close: 150 }] },
      ],
      '2026-01-02',
    )
    expect(rows).toEqual([
      { date: '2026-01-02', a: 100, b: 100 },
      { date: '2026-01-05', a: (60 / 55) * 100, b: 75 },
    ])
  })

  it('leaves a gap where a series has no close', () => {
    const rows = rebase(
      [
        { key: 'a', points: [{ date: '2026-01-01', close: 10 }] },
        { key: 'b', points: [{ date: '2026-01-02', close: 20 }] },
      ],
      null,
    )
    expect(rows).toEqual([
      { date: '2026-01-01', a: 100, b: null },
      { date: '2026-01-02', a: null, b: 100 },
    ])
  })
})
