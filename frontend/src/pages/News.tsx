import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { fetchNews, fetchNewsFilters } from '../api.ts'
import type { NewsCount, NewsItem } from '../api.ts'
import { NewsImage } from '../components/NewsImage.tsx'
import { TagList } from '../components/TagList.tsx'
import { formatCount } from '../format.ts'
import { hasFilters, newsDate, pageCount, readNewsQuery, writeNewsQuery } from '../news.ts'
import type { NewsQuery } from '../news.ts'
import { newsArticleUrl } from '../routes.ts'
import { useApi } from '../useApi.ts'

const SEARCH_DELAY_MS = 350
const EMPTY_QUERY: NewsQuery = { q: '', category: '', tag: '', page: 1 }

export function NewsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const key = searchParams.toString()
  const query = readNewsQuery(searchParams)
  const loadNews = useCallback((signal: AbortSignal) => fetchNews(readNewsQuery(new URLSearchParams(key)), signal), [key])
  const news = useApi(loadNews)
  const filters = useApi(fetchNewsFilters)

  const update = useCallback(
    (changes: Partial<NewsQuery>, replace = false) => {
      setSearchParams((current) => writeNewsQuery({ ...readNewsQuery(current), page: 1, ...changes }), { replace })
    },
    [setSearchParams],
  )

  const [draft, setDraft] = useState(query.q)
  const [syncedQ, setSyncedQ] = useState(query.q)
  if (query.q !== syncedQ) {
    setSyncedQ(query.q)
    if (draft.trim() !== query.q) setDraft(query.q)
  }

  useEffect(() => {
    const value = draft.trim()
    if (value === query.q) return
    const timer = setTimeout(() => update({ q: value }, true), SEARCH_DELAY_MS)
    return () => clearTimeout(timer)
  }, [draft, query.q, update])

  const goToPage = (page: number) => {
    update({ page })
    window.scrollTo({ top: 0 })
  }

  return (
    <>
      <div className="page-heading">
        <h1>News</h1>
        <p className="muted">Market articles from boursenews.ma, newest first</p>
      </div>

      <div className="filter-row">
        <label className="search">
          <span className="chip-group-label">Search</span>
          <input
            type="search"
            className="text-input"
            placeholder="Words in the title or text"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
          />
        </label>
        <FilterSelect
          label="Category"
          allLabel="All categories"
          options={filters.data?.categories ?? []}
          value={query.category}
          onChange={(category) => update({ category })}
        />
        <FilterSelect
          label="Tag"
          allLabel="All tags"
          options={filters.data?.tags ?? []}
          value={query.tag}
          onChange={(tag) => update({ tag })}
        />
        {hasFilters(query) && (
          <button
            type="button"
            className="link-button filter-clear"
            onClick={() => {
              setDraft('')
              setSearchParams(writeNewsQuery(EMPTY_QUERY))
            }}
          >
            Clear filters
          </button>
        )}
      </div>

      {news.error ? (
        <p className="status">Couldn't load news ({news.error}). Is the API running?</p>
      ) : news.data === null ? (
        <p className="status">Loading news…</p>
      ) : (
        <NewsResults
          items={news.data.items}
          total={news.data.total}
          query={query}
          from={`/news${key === '' ? '' : `?${key}`}`}
          onTag={(tag) => update({ tag })}
          onPage={goToPage}
        />
      )}
    </>
  )
}

type FilterSelectProps = {
  label: string
  allLabel: string
  options: NewsCount[]
  value: string
  onChange: (value: string) => void
}

function FilterSelect({ label, allLabel, options, value, onChange }: FilterSelectProps) {
  const known = value === '' || options.some((option) => option.name === value)
  return (
    <label className="search">
      <span className="chip-group-label">{label}</span>
      <select className="select-input" value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">{allLabel}</option>
        {!known && <option value={value}>{value}</option>}
        {options.map((option) => (
          <option key={option.name} value={option.name}>
            {option.name} ({formatCount(option.count)})
          </option>
        ))}
      </select>
    </label>
  )
}

type NewsResultsProps = {
  items: NewsItem[]
  total: number
  query: NewsQuery
  from: string
  onTag: (tag: string) => void
  onPage: (page: number) => void
}

function NewsResults({ items, total, query, from, onTag, onPage }: NewsResultsProps) {
  const pages = pageCount(total)
  if (total === 0) {
    return (
      <section className="panel">
        <p className="muted">
          {hasFilters(query)
            ? 'No articles match these filters.'
            : 'No articles yet. The worker scrapes boursenews.ma every day at 18:00.'}
        </p>
      </section>
    )
  }
  return (
    <>
      <p className="muted results-count">
        {formatCount(total)} {total === 1 ? 'article' : 'articles'}
        {pages > 1 && ` · page ${query.page} of ${formatCount(pages)}`}
      </p>
      <section className="panel news-list" aria-label="Articles">
        {items.map((item) => (
          <NewsRow key={item.id} item={item} activeTag={query.tag} from={from} onTag={onTag} />
        ))}
        {items.length === 0 && <p className="muted news-empty-page">This page is past the last article.</p>}
      </section>
      {pages > 1 && (
        <nav className="pager" aria-label="Pages">
          <button type="button" className="chip" disabled={query.page <= 1} onClick={() => onPage(query.page - 1)}>
            ← Newer
          </button>
          <span className="muted">
            Page {query.page} of {formatCount(pages)}
          </span>
          <button
            type="button"
            className="chip"
            disabled={query.page >= pages}
            onClick={() => onPage(query.page + 1)}
          >
            Older →
          </button>
        </nav>
      )}
    </>
  )
}

type NewsRowProps = {
  item: NewsItem
  activeTag: string
  from: string
  onTag: (tag: string) => void
}

function NewsRow({ item, activeTag, from, onTag }: NewsRowProps) {
  const meta = [newsDate(item), item.category, item.author].filter((part) => part)
  return (
    <article className="news-item">
      <div className="news-text">
        <p className="news-meta">{meta.join(' · ')}</p>
        <h2 className="news-title">
          <Link to={newsArticleUrl(item.id)} state={{ from }}>
            {item.title}
          </Link>
        </h2>
        {item.lead && <p className="news-lead">{item.lead}</p>}
        <TagList tags={item.tags} active={activeTag} onSelect={onTag} />
      </div>
      <NewsImage src={item.image_url} className="news-thumb" />
    </article>
  )
}
