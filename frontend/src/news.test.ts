import { describe, expect, it } from 'vitest'
import { hasFilters, newsApiParams, newsDate, pageCount, readNewsQuery, sourceHost, writeNewsQuery } from './news.ts'

describe('news', () => {
  it('reads the query from the address bar with defaults', () => {
    expect(readNewsQuery(new URLSearchParams('q=dividende&tag=Banques&page=3'))).toEqual({
      q: 'dividende',
      category: '',
      tag: 'Banques',
      page: 3,
    })
    expect(readNewsQuery(new URLSearchParams('page=0')).page).toBe(1)
    expect(readNewsQuery(new URLSearchParams('page=abc')).page).toBe(1)
    expect(readNewsQuery(new URLSearchParams('page=2.5')).page).toBe(1)
  })

  it('writes only the filters that are set', () => {
    expect(writeNewsQuery({ q: '  gaz ', category: 'Marchés', tag: '', page: 1 }).toString()).toBe(
      'q=gaz&category=March%C3%A9s',
    )
    expect(writeNewsQuery({ q: '', category: '', tag: '', page: 2 }).toString()).toBe('page=2')
  })

  it('turns a page number into an API offset', () => {
    expect(newsApiParams({ q: ' ', category: '', tag: 'Banques', page: 3 })).toEqual({
      q: null,
      category: null,
      tag: 'Banques',
      limit: '20',
      offset: '40',
    })
  })

  it('knows when a filter is active', () => {
    expect(hasFilters({ q: ' ', category: '', tag: '', page: 4 })).toBe(false)
    expect(hasFilters({ q: '', category: 'Marchés', tag: '', page: 1 })).toBe(true)
  })

  it('counts pages, with at least one', () => {
    expect(pageCount(0)).toBe(1)
    expect(pageCount(20)).toBe(1)
    expect(pageCount(21)).toBe(2)
  })

  it('shows the parsed date, else the scraped text', () => {
    expect(newsDate({ published: '2025-01-12', date_text: '12 janvier 2025' })).toBe('12 Jan 2025')
    expect(newsDate({ published: null, date_text: 'hier' })).toBe('hier')
    expect(newsDate({ published: null, date_text: null })).toBe('')
  })

  it('names the source site', () => {
    expect(sourceHost('https://www.boursenews.ma/article/marches/x')).toBe('boursenews.ma')
    expect(sourceHost('not a url')).toBe('not a url')
  })
})
