import { describe, expect, it } from 'vitest'
import type { SectorGrid } from './api.ts'
import { divergingLimit, gridValues, sequentialMax } from './sectors.ts'

const grid: SectorGrid = {
  dates: ['2026-12-16', '2026-12-17'],
  rows: [
    { sector: 'Banques', values: [34.2, null] },
    { sector: 'Mines', values: [-1.2, 3.4] },
  ],
}

describe('sectors', () => {
  it('collects the known values', () => {
    expect(gridValues(grid)).toEqual([34.2, -1.2, 3.4])
  })

  it('rounds the color scale ends up to nice numbers', () => {
    expect(sequentialMax(grid)).toBe(50)
    expect(divergingLimit({ ...grid, rows: [{ sector: 'Mines', values: [-1.2, 3.4, 0.5] }] })).toBe(5)
    expect(sequentialMax({ dates: [], rows: [] })).toBe(1)
  })
})
