import { newsApiParams } from './news.ts'
import type { NewsQuery } from './news.ts'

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

export type IndexGroup = 'broad' | 'sector'

export type IndexSummary = {
  name: string
  group: IndexGroup
  date: string
  close: number
  day_change: number | null
  month_return: number | null
  ytd_return: number | null
  year_return: number | null
}

export type IndexHistory = {
  name: string
  points: { date: string; close: number }[]
}

export type IndexPerformance = {
  name: string
  group: IndexGroup
  start_date: string
  end_date: string
  pct_change: number | null
}

export type NewsItem = {
  id: string
  url: string
  title: string
  published: string | null
  date_text: string | null
  category: string | null
  author: string | null
  lead: string | null
  image_url: string | null
  tags: string[]
}

export type NewsPage = {
  total: number
  items: NewsItem[]
}

export type NewsArticle = NewsItem & {
  paragraphs: string[]
}

export type NewsCount = {
  name: string
  count: number
}

export type NewsFilters = {
  categories: NewsCount[]
  tags: NewsCount[]
}

export type MarketActivityDay = {
  date: string
  advancers: number
  decliners: number
  unchanged: number
  advancing_share: number
  active_share: number
  turnover: number | null
}

export type ConcentrationWeek = {
  week: string
  top_share: number | null
}

export type Correlation = {
  symbol: string
  name: string
  correlation: number
  days: number
}

export type SectorRow = {
  sector: string
  values: (number | null)[]
}

export type SectorGrid = {
  dates: string[]
  rows: SectorRow[]
}

export type SectorShareMeasure = 'market-cap' | 'traded-value'
export type SectorPeriod = '1d' | '5d' | 'mtd' | 'ytd'
export type SectorWeighting = 'equal' | 'market_cap'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, statusText: string) {
    super(`${status} ${statusText}`)
    this.status = status
  }
}

function withQuery(path: string, params: Record<string, string | readonly string[] | null>): string {
  const query = new URLSearchParams(
    Object.entries(params).flatMap(([key, value]) =>
      value === null ? [] : typeof value === 'string' ? [[key, value]] : value.map((item) => [key, item]),
    ),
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

export function fetchIndices(signal?: AbortSignal): Promise<IndexSummary[]> {
  return getJson<IndexSummary[]>('/indices', signal)
}

export function fetchIndexHistory(names: readonly string[], signal?: AbortSignal): Promise<IndexHistory[]> {
  return getJson<IndexHistory[]>(withQuery('/indices/history', { names }), signal)
}

export function fetchIndexPerformance(start: string | null, signal?: AbortSignal): Promise<IndexPerformance[]> {
  return getJson<IndexPerformance[]>(withQuery('/indices/performance', { start }), signal)
}

export function fetchNews(query: NewsQuery, signal?: AbortSignal): Promise<NewsPage> {
  return getJson<NewsPage>(withQuery('/news', newsApiParams(query)), signal)
}

export function fetchNewsFilters(signal?: AbortSignal): Promise<NewsFilters> {
  return getJson<NewsFilters>('/news/filters', signal)
}

export function fetchNewsArticle(id: string, signal?: AbortSignal): Promise<NewsArticle> {
  return getJson<NewsArticle>(`/news/${encodeURIComponent(id)}`, signal)
}

export function fetchMarketActivity(signal?: AbortSignal): Promise<MarketActivityDay[]> {
  return getJson<MarketActivityDay[]>('/market/activity', signal)
}

export function fetchConcentration(signal?: AbortSignal): Promise<ConcentrationWeek[]> {
  return getJson<ConcentrationWeek[]>('/market/concentration', signal)
}

export function fetchCorrelations(symbol: string, start: string | null, signal?: AbortSignal): Promise<Correlation[]> {
  return getJson<Correlation[]>(withQuery(assetPath(symbol, '/correlations'), { start }), signal)
}

export function fetchSectorShares(measure: SectorShareMeasure, sessions: number, signal?: AbortSignal): Promise<SectorGrid> {
  return getJson<SectorGrid>(withQuery(`/sectors/${measure}`, { sessions: String(sessions) }), signal)
}

export function fetchSectorReturns(
  sessions: number,
  period: SectorPeriod,
  weighting: SectorWeighting,
  signal?: AbortSignal,
): Promise<SectorGrid> {
  return getJson<SectorGrid>(
    withQuery('/sectors/returns', { sessions: String(sessions), period, weighting }),
    signal,
  )
}
