import type { SectorGrid } from './api.ts'
import { niceLimit, percentile } from './colors.ts'

export const SESSION_OPTIONS = [20, 30, 60, 120] as const
export type SessionCount = (typeof SESSION_OPTIONS)[number]

export const PERIOD_OPTIONS = ['1D', '5D', 'MTD', 'YTD'] as const
export type PeriodOption = (typeof PERIOD_OPTIONS)[number]

export const WEIGHTING_OPTIONS = ['Equal', 'Market cap'] as const
export type WeightingOption = (typeof WEIGHTING_OPTIONS)[number]

const DIVERGING_PERCENTILE = 0.95

export function gridValues(grid: SectorGrid): number[] {
  return grid.rows.flatMap((row) => row.values.filter((value): value is number => value !== null))
}

export function sequentialMax(grid: SectorGrid): number {
  return niceLimit(Math.max(0, ...gridValues(grid)))
}

export function divergingLimit(grid: SectorGrid): number {
  return niceLimit(percentile(gridValues(grid).map(Math.abs), DIVERGING_PERCENTILE))
}
