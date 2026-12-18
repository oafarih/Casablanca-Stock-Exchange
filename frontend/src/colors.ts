import { DIVERGING, TEXT_ON_LIGHT, TEXT_PRIMARY } from './theme.ts'

type Lab = [number, number, number]

function toLinear(channel: number): number {
  const value = channel / 255
  return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4
}

function toChannel(linear: number): number {
  const clamped = Math.min(1, Math.max(0, linear))
  const value = clamped <= 0.0031308 ? 12.92 * clamped : 1.055 * clamped ** (1 / 2.4) - 0.055
  return Math.round(Math.min(1, Math.max(0, value)) * 255)
}

function rgb(hex: string): [number, number, number] {
  const value = hex.replace('#', '')
  return [0, 2, 4].map((offset) => Number.parseInt(value.slice(offset, offset + 2), 16)) as [number, number, number]
}

export function hexToOklab(hex: string): Lab {
  const [r, g, b] = rgb(hex).map(toLinear)
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ]
}

export function oklabToHex([lightness, a, b]: Lab): string {
  const l = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
  const m = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
  const s = (lightness - 0.0894841775 * a - 1.291485548 * b) ** 3
  const channels = [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ]
  return `#${channels.map((channel) => toChannel(channel).toString(16).padStart(2, '0')).join('')}`
}

export function mix(from: string, to: string, amount: number): string {
  const t = Math.min(1, Math.max(0, amount))
  const start = hexToOklab(from)
  const end = hexToOklab(to)
  return oklabToHex(start.map((value, index) => value + (end[index] - value) * t) as Lab)
}

export function sequentialColor(ramp: readonly [string, string], value: number, max: number): string {
  return mix(ramp[0], ramp[1], max > 0 ? value / max : 0)
}

export function divergingColor(value: number, limit: number): string {
  const amount = limit > 0 ? Math.min(1, Math.abs(value) / limit) : 0
  return mix(DIVERGING.middle, value < 0 ? DIVERGING.negative : DIVERGING.positive, amount)
}

function luminance(hex: string): number {
  const [r, g, b] = rgb(hex).map(toLinear)
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

export function contrast(first: string, second: string): number {
  const [light, dark] = [luminance(first), luminance(second)].sort((left, right) => right - left)
  return (light + 0.05) / (dark + 0.05)
}

export function readableText(fill: string): string {
  return contrast(fill, TEXT_PRIMARY) >= contrast(fill, TEXT_ON_LIGHT) ? TEXT_PRIMARY : TEXT_ON_LIGHT
}

export function percentile(values: readonly number[], fraction: number): number {
  if (values.length === 0) return 0
  const sorted = [...values].sort((left, right) => left - right)
  return sorted[Math.min(sorted.length - 1, Math.floor(fraction * sorted.length))]
}

export function niceLimit(value: number): number {
  if (value <= 0) return 1
  const magnitude = 10 ** Math.floor(Math.log10(value))
  const step = [1, 2, 2.5, 5, 10].find((multiple) => multiple * magnitude >= value) ?? 10
  return step * magnitude
}
