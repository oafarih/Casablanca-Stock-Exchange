export function assetUrl(symbol: string): string {
  return `/assets/${encodeURIComponent(symbol)}`
}

export function indexUrl(name: string): string {
  return `/indices/${encodeURIComponent(name)}`
}
