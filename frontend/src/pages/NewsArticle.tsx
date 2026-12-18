import { useCallback } from 'react'
import { Link, useLocation, useParams } from 'react-router'
import { fetchNewsArticle } from '../api.ts'
import type { NewsArticle } from '../api.ts'
import { NewsImage } from '../components/NewsImage.tsx'
import { TagList } from '../components/TagList.tsx'
import { newsDate, sourceHost } from '../news.ts'
import { useApi } from '../useApi.ts'

const MISSING_STATUSES = [404, 422]

export function NewsArticlePage() {
  const { id = '' } = useParams()
  return <ArticleLoader key={id} id={id} />
}

function BackLink() {
  const location = useLocation()
  const state = location.state as { from?: unknown } | null
  const to = typeof state?.from === 'string' ? state.from : '/news'
  return (
    <Link to={to} className="back-link">
      ← News
    </Link>
  )
}

function ArticleLoader({ id }: { id: string }) {
  const load = useCallback((signal: AbortSignal) => fetchNewsArticle(id, signal), [id])
  const article = useApi(load)

  if (article.status !== null && MISSING_STATUSES.includes(article.status)) {
    return (
      <div className="status">
        <p>This article isn't in the database.</p>
        <BackLink />
      </div>
    )
  }
  if (article.error) {
    return <p className="status">Couldn't load the article ({article.error}). Is the API running?</p>
  }
  if (article.data === null) {
    return <p className="status">Loading the article…</p>
  }
  return <ArticleView article={article.data} />
}

function ArticleView({ article }: { article: NewsArticle }) {
  const meta = [newsDate(article), article.category, article.author].filter((part) => part)
  return (
    <>
      <BackLink />
      <article className="article">
        <header className="article-header">
          <p className="news-meta">{meta.join(' · ')}</p>
          <h1>{article.title}</h1>
          {article.lead && <p className="article-lead">{article.lead}</p>}
        </header>
        <NewsImage src={article.image_url} className="article-image" />
        {article.paragraphs.length > 0 ? (
          <div className="article-body">
            {article.paragraphs.map((paragraph, index) => (
              <p key={index}>{paragraph}</p>
            ))}
          </div>
        ) : (
          <p className="muted">Only the listing summary was saved for this article.</p>
        )}
        <TagList tags={article.tags} />
        <a href={article.url} className="external-link" target="_blank" rel="noopener noreferrer">
          Read the original on {sourceHost(article.url)} ↗
        </a>
      </article>
    </>
  )
}
