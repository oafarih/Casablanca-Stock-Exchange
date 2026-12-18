import { describe, expect, it } from 'vitest'
import {
  contrast,
  divergingColor,
  hexToOklab,
  mix,
  niceLimit,
  oklabToHex,
  percentile,
  readableText,
  sequentialColor,
} from './colors.ts'
import { DIVERGING, SEQUENTIAL_BLUE, TEXT_ON_LIGHT, TEXT_PRIMARY } from './theme.ts'

describe('colors', () => {
  it('round-trips hex through OKLab', () => {
    for (const hex of ['#338ced', '#eb6263', '#383838', '#000000', '#ffffff']) {
      expect(oklabToHex(hexToOklab(hex))).toBe(hex)
    }
  })

  it('mixes between the two ends and clamps', () => {
    expect(mix('#000000', '#ffffff', 0)).toBe('#000000')
    expect(mix('#000000', '#ffffff', 2)).toBe('#ffffff')
    expect(hexToOklab(mix('#000000', '#ffffff', 0.5))[0]).toBeCloseTo(0.5, 2)
  })

  it('gets lighter as a sequential value grows', () => {
    const lightness = [0, 25, 50, 75, 100].map((value) => hexToOklab(sequentialColor(SEQUENTIAL_BLUE, value, 100))[0])
    expect(lightness).toEqual([...lightness].sort((left, right) => left - right))
    expect(sequentialColor(SEQUENTIAL_BLUE, 5, 0)).toBe(SEQUENTIAL_BLUE[0])
  })

  it('is gray at zero and takes the sign hue on each side', () => {
    expect(divergingColor(0, 3)).toBe(DIVERGING.middle)
    expect(divergingColor(3, 3)).toBe(DIVERGING.positive)
    expect(divergingColor(-9, 3)).toBe(DIVERGING.negative)
  })

  it('picks the text color with more contrast', () => {
    expect(readableText(DIVERGING.middle)).toBe(TEXT_PRIMARY)
    expect(readableText('#cce3fd')).toBe(TEXT_ON_LIGHT)
    expect(contrast('#ffffff', '#000000')).toBeCloseTo(21, 5)
  })

  it('reads percentiles and rounds limits up to nice numbers', () => {
    expect(percentile([5, 1, 4, 2, 3], 0.5)).toBe(3)
    expect(percentile([], 0.9)).toBe(0)
    expect(niceLimit(3.2)).toBe(5)
    expect(niceLimit(0.42)).toBe(0.5)
    expect(niceLimit(0)).toBe(1)
  })
})
