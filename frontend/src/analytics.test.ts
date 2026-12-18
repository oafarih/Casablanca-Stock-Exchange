import { describe, expect, it } from 'vitest'
import {
  cumulativeReturn,
  dailyReturns,
  drawdown,
  mergeSeries,
  ratio,
  rollingSharpe,
  rollingVolatility,
  TRADING_DAYS,
} from './analytics.ts'

const rows = [
  { date: '2026-01-01', close: 100 },
  { date: '2026-01-02', close: null },
  { date: '2026-01-05', close: 110 },
  { date: '2026-01-06', close: 99 },
  { date: '2026-01-07', close: 121 },
]

describe('analytics', () => {
  it('computes daily returns between known closes', () => {
    expect(dailyReturns(rows).map((row) => [row.date, row.value])).toEqual([
      ['2026-01-05', expect.closeTo(0.1)],
      ['2026-01-06', expect.closeTo(-0.1)],
      ['2026-01-07', expect.closeTo(121 / 99 - 1)],
    ])
  })

  it('measures the return from the first close in range', () => {
    expect(cumulativeReturn(rows, null).map((row) => row.value)).toEqual([
      0,
      expect.closeTo(10),
      expect.closeTo(-1),
      expect.closeTo(21),
    ])
    expect(cumulativeReturn(rows, '2026-01-05')[0].value).toBe(0)
  })

  it('measures the drop from the running peak in range', () => {
    expect(drawdown(rows, null).map((row) => row.value)).toEqual([0, 0, expect.closeTo(-10), 0])
  })

  it('annualizes the rolling standard deviation once the window is full', () => {
    const returns = [0.01, -0.01, 0.01, -0.01].map((value, index) => ({ date: `d${index}`, value }))
    const result = rollingVolatility(returns, 2).map((row) => row.value)
    expect(result[0]).toBeNull()
    expect(result[1]).toBeCloseTo(Math.sqrt(0.0002) * Math.sqrt(TRADING_DAYS) * 100, 10)
  })

  it('computes a rolling Sharpe ratio and skips flat windows', () => {
    const returns = [0.01, 0.03, 0.02, 0.02].map((value, index) => ({ date: `d${index}`, value }))
    const result = rollingSharpe(returns, 2, 0).map((row) => row.value)
    expect(result[0]).toBeNull()
    expect(result[1]).toBeCloseTo((0.02 / 0.01) * Math.sqrt(TRADING_DAYS), 10)
    expect(result[3]).toBeNull()
  })

  it('divides two fields as a percentage', () => {
    const values = ratio(
      [
        { date: 'a', top: 5, bottom: 200 },
        { date: 'b', top: 5, bottom: 0 },
        { date: 'c', top: null, bottom: 1 },
      ],
      (row) => row.top,
      (row) => row.bottom,
    )
    expect(values.map((row) => row.value)).toEqual([2.5, null, null])
  })

  it('merges named series by date', () => {
    expect(
      mergeSeries({
        asset: [{ date: '2026-01-02', value: 1 }],
        masi: [
          { date: '2026-01-01', value: 2 },
          { date: '2026-01-02', value: 3 },
        ],
      }),
    ).toEqual([
      { date: '2026-01-01', asset: null, masi: 2 },
      { date: '2026-01-02', asset: 1, masi: 3 },
    ])
  })
})
