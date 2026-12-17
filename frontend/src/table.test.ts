import { describe, expect, it } from 'vitest'
import { nextSort, sortRows } from './table.ts'

type Row = { name: string; value: number | null }

const rows: Row[] = [
  { name: 'Banks', value: 100 },
  { name: 'Telecoms', value: 300 },
  { name: 'Old', value: null },
]

describe('sortRows', () => {
  it('sorts numbers and keeps empty values last either way', () => {
    expect(sortRows(rows, { key: 'value', direction: 'descending' }).map((row) => row.name)).toEqual([
      'Telecoms',
      'Banks',
      'Old',
    ])
    expect(sortRows(rows, { key: 'value', direction: 'ascending' }).map((row) => row.name)).toEqual([
      'Banks',
      'Telecoms',
      'Old',
    ])
  })

  it('keeps the original order without a sort', () => {
    expect(sortRows(rows, null)).toEqual(rows)
  })

  it('sorts text alphabetically', () => {
    expect(sortRows(rows, { key: 'name', direction: 'descending' }).map((row) => row.name)).toEqual([
      'Telecoms',
      'Old',
      'Banks',
    ])
  })
})

describe('nextSort', () => {
  it('flips the direction on the same column', () => {
    expect(nextSort({ key: 'value', direction: 'descending' }, 'value', ['name'])).toEqual({
      key: 'value',
      direction: 'ascending',
    })
  })

  it('starts text columns A to Z and number columns largest first', () => {
    expect(nextSort(null, 'name', ['name']).direction).toBe('ascending')
    expect(nextSort({ key: 'value', direction: 'descending' }, 'name', ['name']).direction).toBe('ascending')
    expect(nextSort({ key: 'name', direction: 'ascending' }, 'value', ['name']).direction).toBe('descending')
  })
})
