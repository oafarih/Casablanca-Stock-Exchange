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

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`/api${path}`, { signal })
  if (!response.ok) {
    throw new Error(`${response.status} ${response.statusText}`)
  }
  return (await response.json()) as T
}

export function fetchOverview(signal?: AbortSignal): Promise<Overview> {
  return getJson<Overview>('/market/overview', signal)
}

export function fetchMarketDaily(signal?: AbortSignal): Promise<MarketDay[]> {
  return getJson<MarketDay[]>('/market/daily', signal)
}
