export const RANGES = ['1M', '3M', '6M', '1Y', 'YTD', 'All'] as const
export type RangeKey = (typeof RANGES)[number]

export const AVERAGE_WINDOWS = [5, 10, 20, 50, 100] as const
export type AverageWindow = (typeof AVERAGE_WINDOWS)[number]

export type ChartPoint = {
  date: string
  value: number
  average: number | null
}

const DAY_MS = 86_400_000
const RANGE_DAYS: Record<Exclude<RangeKey, 'YTD' | 'All'>, number> = {
  '1M': 30,
  '3M': 91,
  '6M': 182,
  '1Y': 365,
}

export function rangeStart(lastDate: string, range: RangeKey): string | null {
  if (range === 'All') return null
  const last = new Date(`${lastDate}T00:00:00Z`)
  if (range === 'YTD') return `${last.getUTCFullYear()}-01-01`
  return new Date(last.getTime() - RANGE_DAYS[range] * DAY_MS).toISOString().slice(0, 10)
}

export function movingAverage(values: number[], window: number): number[] {
  const result: number[] = []
  let sum = 0
  values.forEach((value, index) => {
    sum += value
    if (index >= window) sum -= values[index - window]
    result.push(sum / Math.min(index + 1, window))
  })
  return result
}

export type DatedRow<F extends string> = { date: string } & Record<F, number | null>

export function buildSeries<F extends string>(
  rows: readonly DatedRow<F>[],
  field: F,
  window: number | null,
  start: string | null,
): ChartPoint[] {
  const known = rows.filter((row) => row[field] !== null)
  const values = known.map((row) => row[field] as number)
  const averages = window === null ? null : movingAverage(values, window)
  return known
    .map((row, index) => ({
      date: row.date,
      value: values[index],
      average: averages === null ? null : averages[index],
    }))
    .filter((point) => start === null || point.date >= start)
}

export function stepDay(days: readonly string[], current: string, direction: -1 | 1): string | null {
  if (direction === 1) return days.find((day) => day > current) ?? null
  return days.findLast((day) => day < current) ?? null
}
