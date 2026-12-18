const DAY_MS = 86_400_000
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

const SCALES: [number, string][] = [
  [1e12, 'T'],
  [1e9, 'B'],
  [1e6, 'M'],
  [1e3, 'K'],
]

function parts(date: string): [number, number, number] {
  const [year, month, day] = date.split('-').map(Number)
  return [year, month, day]
}

export function formatDate(date: string): string {
  const [year, month, day] = parts(date)
  return `${day} ${MONTHS[month - 1]} ${year}`
}

export function formatAxisDate(date: string): string {
  const [year, month] = parts(date)
  return `${MONTHS[month - 1]} ${String(year).slice(2)}`
}

export function formatMad(value: number): string {
  const scale = SCALES.find(([size]) => Math.abs(value) >= size && size >= 1e6)
  if (!scale) return `${value.toLocaleString('en-US', { maximumFractionDigits: 0 })} MAD`
  return `${(value / scale[0]).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${scale[1]} MAD`
}

export function formatIndex(value: number): string {
  return value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

export function formatPct(value: number): string {
  return `${Math.abs(value).toFixed(2)}%`
}

export function daysBetween(start: string, end: string): number {
  return Math.round((Date.parse(end) - Date.parse(start)) / DAY_MS)
}

export function formatShortDate(date: string): string {
  const [, month, day] = parts(date)
  return `${day} ${MONTHS[month - 1]}`
}

export type AxisScale = {
  ticks: number[]
  format: (value: number) => string
}

const NICE_STEPS = [1, 2, 2.5, 5, 10]

function decimalsOf(value: number): number {
  const text = Number(value.toPrecision(12)).toString()
  if (text.includes('e-')) return Number(text.split('e-')[1])
  return text.includes('.') ? text.split('.')[1].length : 0
}

export function axisScale(min: number, max: number, compact: boolean, count = 5): AxisScale {
  const pad = min === max ? Math.abs(min) * 0.01 || 1 : 0
  const low = min - pad
  const high = max + pad
  const rough = (high - low) / (count - 1)
  const magnitude = 10 ** Math.floor(Math.log10(rough))
  const step = NICE_STEPS.map((multiple) => multiple * magnitude).find((candidate) => candidate >= rough) ?? rough
  const ticks: number[] = []
  for (let tick = Math.floor(low / step) * step; tick < high + step; tick += step) {
    ticks.push(Number(tick.toPrecision(12)))
    if (tick >= high) break
  }
  const largest = Math.max(Math.abs(ticks[0]), Math.abs(ticks[ticks.length - 1]))
  const [size, suffix] = compact ? (SCALES.find(([scale]) => largest >= scale) ?? [1, '']) : [1, '']
  const digits = decimalsOf(step / size)
  return {
    ticks,
    format: (value) =>
      value === 0
        ? '0'
        : `${(value / size).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })}${suffix}`,
  }
}

export function formatMadDetail(value: number): string {
  const scale = SCALES.find(([size]) => Math.abs(value) >= size && size <= 1e9)
  if (!scale) return `${formatCount(value)} MAD`
  return `${(value / scale[0]).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${scale[1]} MAD`
}

export function formatPrice(value: number): string {
  return `${formatIndex(value)} MAD`
}

export function formatCount(value: number): string {
  return value.toLocaleString('en-US', { maximumFractionDigits: 0 })
}

export function formatShare(value: number): string {
  return `${value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%`
}

export function formatSignedPct(value: number): string {
  const sign = value > 0 ? '+' : value < 0 ? '−' : ''
  return `${sign}${Math.abs(value).toFixed(2)}%`
}

export function formatDecimal(value: number, digits = 2): string {
  const text = Math.abs(value).toFixed(digits)
  return value < 0 && Number(text) !== 0 ? `−${text}` : text
}

export function truncate(text: string, length: number): string {
  return text.length <= length ? text : `${text.slice(0, length - 1).trimEnd()}…`
}
