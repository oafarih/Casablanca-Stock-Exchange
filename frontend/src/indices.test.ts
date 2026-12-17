import { describe, expect, it } from 'vitest'
import { MAX_COMPARED, addCompared, initialCompared, removeCompared, shortIndexName } from './indices.ts'

describe('shortIndexName', () => {
  it('shortens sector indices and keeps broad ones', () => {
    expect(shortIndexName('MASI BANQUES')).toBe('Banques')
    expect(shortIndexName('MASI 20')).toBe('MASI 20')
  })
})

describe('compared indices', () => {
  it('keeps each index on its color slot when another is removed', () => {
    const three = initialCompared(['MASI', 'MASI 20', 'MASI MID AND SMALL CAP', 'MASI BANQUES'])
    expect(three.map((item) => item.slot)).toEqual([0, 1, 2])
    const two = removeCompared(three, 'MASI 20')
    expect(two).toEqual([
      { name: 'MASI', slot: 0 },
      { name: 'MASI MID AND SMALL CAP', slot: 2 },
    ])
    expect(addCompared(two, 'MASI BANQUES')).toContainEqual({ name: 'MASI BANQUES', slot: 1 })
  })

  it('ignores duplicates and stops at the maximum', () => {
    const full = ['A', 'B', 'C', 'D', 'E'].reduce(addCompared, [])
    expect(full).toHaveLength(MAX_COMPARED)
    expect(addCompared(full, 'F')).toEqual(full)
    expect(addCompared(full, 'A')).toEqual(full)
  })

  it('starts with the defaults that exist', () => {
    expect(initialCompared(['MASI', 'MASI BANQUES'])).toEqual([{ name: 'MASI', slot: 0 }])
  })
})
