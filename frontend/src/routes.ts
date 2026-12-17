export function assetUrl(symbol: string): string {
  return `/assets/${encodeURIComponent(symbol)}`
}
