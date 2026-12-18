import { describe, expect, it } from 'vitest'
import {
  axisScale,
  daysBetween,
  formatAxisDate,
  formatCount,
  formatDate,
  formatDecimal,
  formatMad,
  formatMadDetail,
  formatPct,
  formatPrice,
  formatShare,
  formatSignedPct,
  formatShortDate,
  truncate,
} from './format.ts'

describe('format', () => {
  it('formats dates without time zone shifts', () => {
    expect(formatDate('2026-12-01')).toBe('1 Dec 2026')
    expect(formatAxisDate('2026-12-01')).toBe('Dec 26')
    expect(formatShortDate('2026-01-09')).toBe('9 Jan')
  })

  it('counts the days between two dates', () => {
    expect(daysBetween('2026-01-01', '2026-03-01')).toBe(59)
    expect(daysBetween('2026-03-28', '2026-03-30')).toBe(2)
  })


  it('formats MAD amounts', () => {
    expect(formatMad(812_430_000_000)).toBe('812.43 B MAD')
    expect(formatMad(245_300_000)).toBe('245.30 M MAD')
    expect(formatMad(5_000)).toBe('5,000 MAD')
  })

  it('formats percentages without a sign', () => {
    expect(formatPct(-1.234)).toBe('1.23%')
  })
})

describe('axisScale', () => {
  it('picks round ticks that cover the data', () => {
    expect(axisScale(0.95e12, 1.48e12, true).ticks).toEqual([0.8e12, 1e12, 1.2e12, 1.4e12, 1.6e12])
    expect(axisScale(19_560, 20_650, false).ticks).toEqual([19_500, 20_000, 20_500, 21_000])
  })

  it('shows as many decimals as the step needs', () => {
    const tight = axisScale(1.4605e12, 1.4705e12, true)
    expect(tight.ticks.map(tight.format)).toEqual(['1.4600T', '1.4625T', '1.4650T', '1.4675T', '1.4700T', '1.4725T'])
    const wide = axisScale(200e6, 335e6, true)
    expect(wide.ticks.map(wide.format)).toEqual(['200M', '250M', '300M', '350M'])
    const index = axisScale(19_560, 20_650, false)
    expect(index.format(19_750)).toBe('19,750')
  })

  it('writes zero without a unit', () => {
    const fromZero = axisScale(0, 1.4e6, true)
    expect(fromZero.ticks.map(fromZero.format)).toEqual(['0', '0.5M', '1.0M', '1.5M'])
  })

  it('pads a flat series', () => {
    expect(axisScale(100, 100, false).ticks.length).toBeGreaterThan(1)
  })
})

describe('formatMadDetail', () => {
  it('keeps enough precision to compare nearby values', () => {
    expect(formatMadDetail(1_466_520_000_000)).toBe('1,466.52 B MAD')
    expect(formatMadDetail(274_404_217)).toBe('274.40 M MAD')
    expect(formatMadDetail(48_250)).toBe('48.25 K MAD')
    expect(formatMadDetail(812.4)).toBe('812 MAD')
  })
})

describe('asset formats', () => {
  it('formats prices, counts and shares', () => {
    expect(formatPrice(512.3)).toBe('512.30 MAD')
    expect(formatCount(12_345.6)).toBe('12,346')
    expect(formatShare(4.5)).toBe('4.50%')
  })
})

describe('formatSignedPct', () => {
  it('shows the sign of a change', () => {
    expect(formatSignedPct(2.345)).toBe('+2.35%')
    expect(formatSignedPct(-1.2)).toBe('−1.20%')
    expect(formatSignedPct(0)).toBe('0.00%')
  })

  it('formats decimals with a real minus sign and truncates long names', () => {
    expect(formatDecimal(0.8512)).toBe('0.85')
    expect(formatDecimal(-0.4)).toBe('−0.40')
    expect(formatDecimal(-0.001)).toBe('0.00')
    expect(truncate('ITISSALAT AL-MAGHRIB', 10)).toBe('ITISSALAT…')
    expect(truncate('ATW', 10)).toBe('ATW')
  })
})
