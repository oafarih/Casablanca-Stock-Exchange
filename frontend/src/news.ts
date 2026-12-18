import type { NewsItem } from './api.ts'
import { formatDate } from './format.ts'

export const NEWS_PAGE_SIZE = 20

export type NewsQuery = {
  q: string
  category: string
  tag: string
  page: number
}

export function readNewsQuery(params: URLSearchParams): NewsQuery {
  const page = Number(params.get('page'))
  return {
    q: params.get('q') ?? '',
    category: params.get('category') ?? '',
    tag: params.get('tag') ?? '',
    page: Number.isInteger(page) && page > 1 ? page : 1,
  }
}

export function writeNewsQuery(query: NewsQuery): URLSearchParams {
  const params = new URLSearchParams()
  const q = query.q.trim()
  if (q !== '') params.set('q', q)
  if (query.category !== '') params.set('category', query.category)
  if (query.tag !== '') params.set('tag', query.tag)
  if (query.page > 1) params.set('page', String(query.page))
  return params
}

export function newsApiParams(query: NewsQuery): Record<string, string | null> {
  const q = query.q.trim()
  return {
    q: q === '' ? null : q,
    category: query.category === '' ? null : query.category,
    tag: query.tag === '' ? null : query.tag,
    limit: String(NEWS_PAGE_SIZE),
    offset: String((query.page - 1) * NEWS_PAGE_SIZE),
  }
}

export function hasFilters(query: NewsQuery): boolean {
  return query.q.trim() !== '' || query.category !== '' || query.tag !== ''
}

export function pageCount(total: number): number {
  return Math.max(1, Math.ceil(total / NEWS_PAGE_SIZE))
}

export function newsDate(item: Pick<NewsItem, 'published' | 'date_text'>): string {
  return item.published === null ? (item.date_text ?? '') : formatDate(item.published)
}

export function sourceHost(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}
