export type MarketDay = {
  date: string
  masi: number | null
  market_cap: number | null
  volume: number | null
}

export type Change = {
  date: string
  value: number
  previous: number | null
  pct_change: number | null
}

export type Overview = {
  date: string
  masi: Change | null
  market_cap: Change | null
  volume: Change | null
}

export type AssetSummary = {
  symbol: string
  name: string
  sector: string | null
  date: string
  close: number | null
  pct_change: number | null
  market_cap: number | null
  traded_value: number | null
  listed: boolean
}

export type AssetDetail = {
  symbol: string
  name: string
  sector: string | null
  first_date: string
  date: string
  listed: boolean
  market_weight: number | null
  close: Change | null
  market_cap: Change | null
  traded_value: Change | null
}

export type AssetDay = {
  date: string
  open: number | null
  high: number | null
  low: number | null
  close: number | null
  shares_traded: number | null
  traded_value: number | null
  transactions: number | null
  market_cap: number | null
  market_weight: number | null
}

export type Trade = {
  market: string | null
  price: number | null
  quantity: number | null
  value: number | null
  contracts: number | null
}

export type AssetTrades = {
  date: string | null
  trades: Trade[]
}

export type PriceBin = {
  low: number
  high: number
  traded_value: number
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, statusText: string) {
    super(`${status} ${statusText}`)
    this.status = status
  }
}

function withQuery(path: string, params: Record<string, string | null>): string {
  const query = new URLSearchParams(
    Object.entries(params).filter((entry): entry is [string, string] => entry[1] !== null),
  ).toString()
  return query === '' ? path : `${path}?${query}`
}

function assetPath(symbol: string, suffix = ''): string {
  return `/assets/${encodeURIComponent(symbol)}${suffix}`
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`/api${path}`, { signal })
  if (!response.ok) {
    throw new ApiError(response.status, response.statusText)
  }
  return (await response.json()) as T
}

export function fetchOverview(signal?: AbortSignal): Promise<Overview> {
  return getJson<Overview>('/market/overview', signal)
}

export function fetchMarketDaily(signal?: AbortSignal): Promise<MarketDay[]> {
  return getJson<MarketDay[]>('/market/daily', signal)
}

export function fetchAssets(signal?: AbortSignal): Promise<AssetSummary[]> {
  return getJson<AssetSummary[]>('/assets', signal)
}

export function fetchAsset(symbol: string, signal?: AbortSignal): Promise<AssetDetail> {
  return getJson<AssetDetail>(assetPath(symbol), signal)
}

export function fetchAssetDaily(symbol: string, signal?: AbortSignal): Promise<AssetDay[]> {
  return getJson<AssetDay[]>(assetPath(symbol, '/daily'), signal)
}

export function fetchAssetTrades(symbol: string, day: string | null, signal?: AbortSignal): Promise<AssetTrades> {
  return getJson<AssetTrades>(withQuery(assetPath(symbol, '/trades'), { day }), signal)
}

export function fetchVolumeProfile(symbol: string, start: string | null, signal?: AbortSignal): Promise<PriceBin[]> {
  return getJson<PriceBin[]>(withQuery(assetPath(symbol, '/volume-profile'), { start }), signal)
}
