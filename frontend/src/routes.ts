export function assetUrl(symbol: string): string {
  return `/assets/${encodeURIComponent(symbol)}`
}

export function indexUrl(name: string): string {
  return `/indices/${encodeURIComponent(name)}`
}

export function newsUrl(params?: URLSearchParams): string {
  const query = params?.toString() ?? ''
  return query === '' ? '/news' : `/news?${query}`
}

export function newsTagUrl(tag: string): string {
  return newsUrl(new URLSearchParams({ tag }))
}

export function newsArticleUrl(id: string): string {
  return `/news/${encodeURIComponent(id)}`
}
