import type { SeriesPoint } from './series.ts'

export const TRADING_DAYS = 252
export const RISK_FREE_RATE = 0.025
export const PERCENT = 100

export type ValueRow = { date: string; value: number | null }
type CloseRow = { date: string; close: number | null }

function knownCloses<T extends CloseRow>(rows: readonly T[]): (T & { close: number })[] {
  return rows.filter((row): row is T & { close: number } => row.close !== null && row.close > 0)
}

export function dailyReturns(rows: readonly CloseRow[]): ValueRow[] {
  const known = knownCloses(rows)
  return known.slice(1).map((row, index) => ({ date: row.date, value: row.close / known[index].close - 1 }))
}

function inRange<T extends { date: string }>(rows: readonly T[], start: string | null): T[] {
  return rows.filter((row) => start === null || row.date >= start)
}

export function cumulativeReturn(rows: readonly CloseRow[], start: string | null): ValueRow[] {
  const known = inRange(knownCloses(rows), start)
  const base = known[0]?.close
  return known.map((row) => ({ date: row.date, value: (row.close / base - 1) * PERCENT }))
}

export function drawdown(rows: readonly CloseRow[], start: string | null): ValueRow[] {
  let peak = 0
  return inRange(knownCloses(rows), start).map((row) => {
    peak = Math.max(peak, row.close)
    return { date: row.date, value: (row.close / peak - 1) * PERCENT }
  })
}

function rolling(
  rows: readonly ValueRow[],
  window: number,
  measure: (values: number[]) => number | null,
): ValueRow[] {
  return rows.map((row, index) => {
    if (index + 1 < window) return { date: row.date, value: null }
    const values = rows.slice(index + 1 - window, index + 1).map((item) => item.value ?? 0)
    return { date: row.date, value: measure(values) }
  })
}

function mean(values: readonly number[]): number {
  return values.reduce((sum, value) => sum + value, 0) / values.length
}

function deviation(values: readonly number[], ddof: number): number | null {
  if (values.length - ddof <= 0) return null
  const average = mean(values)
  return Math.sqrt(values.reduce((sum, value) => sum + (value - average) ** 2, 0) / (values.length - ddof))
}

export function rollingVolatility(returns: readonly ValueRow[], window: number): ValueRow[] {
  return rolling(returns, window, (values) => {
    const spread = deviation(values, 1)
    return spread === null ? null : spread * Math.sqrt(TRADING_DAYS) * PERCENT
  })
}

export function rollingSharpe(returns: readonly ValueRow[], window: number, riskFree = RISK_FREE_RATE): ValueRow[] {
  return rolling(returns, window, (values) => {
    const excess = values.map((value) => value - riskFree / TRADING_DAYS)
    const spread = deviation(excess, 0)
    return spread === null || spread === 0 ? null : (mean(excess) / spread) * Math.sqrt(TRADING_DAYS)
  })
}

export function ratio<T extends { date: string }>(
  rows: readonly T[],
  numerator: (row: T) => number | null,
  denominator: (row: T) => number | null,
): ValueRow[] {
  return rows.map((row) => {
    const top = numerator(row)
    const bottom = denominator(row)
    return { date: row.date, value: top === null || !bottom ? null : (top / bottom) * PERCENT }
  })
}

export function mergeSeries(series: Record<string, readonly ValueRow[]>): SeriesPoint[] {
  const keys = Object.keys(series)
  const rows = new Map<string, SeriesPoint>()
  for (const key of keys) {
    for (const row of series[key]) {
      const point = rows.get(row.date) ?? (Object.fromEntries([['date', row.date], ...keys.map((name) => [name, null])]) as SeriesPoint)
      point[key] = row.value
      rows.set(row.date, point)
    }
  }
  return [...rows.values()].sort((left, right) => left.date.localeCompare(right.date))
}
