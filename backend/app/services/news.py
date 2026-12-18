import datetime as dt
import re

from sqlalchemy import Engine, String, any_, func, literal, select

from app.db.models import NewsArticle

PAGE_SIZE = 20
TOP_TAGS = 30
PARAGRAPH_BREAK = "\n\n"
ACCENTED = "àâäáãéèêëíìîïóòôöõúùûüçñÀÂÄÉÈÊËÎÏÔÖÙÛÜÇ"
PLAIN = "aaaaaeeeeiiiiooooouuuucnaaaeeeeiioouuuc"
FOLD = str.maketrans(ACCENTED, PLAIN)
FRENCH_MONTHS = {
    "janvier": 1,
    "fevrier": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "decembre": 12,
    "janv": 1,
    "fev": 2,
    "fevr": 2,
    "avr": 4,
    "juil": 7,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
WORD_DATE = re.compile(r"(\d{1,2})(?:er)?\s+([a-z]+)\.?\s+(\d{4})")
NUMERIC_DATE = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})")
ISO_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
TIME = re.compile(r"(\d{1,2})\s*[h:]\s*(\d{2})")
SEARCH_COLUMNS = (
    NewsArticle.title,
    NewsArticle.title_listing,
    NewsArticle.lead,
    NewsArticle.excerpt_listing,
    NewsArticle.body,
)


def fold(text: str) -> str:
    return text.lower().translate(FOLD)


def _day(text: str) -> tuple[int, int, int] | None:
    if match := WORD_DATE.search(text):
        month = FRENCH_MONTHS.get(match[2])
        if month is not None:
            return int(match[3]), month, int(match[1])
    if match := NUMERIC_DATE.search(text):
        return int(match[3]), int(match[2]), int(match[1])
    if match := ISO_DATE.search(text):
        return int(match[1]), int(match[2]), int(match[3])
    return None


def parse_news_date(text: str | None) -> dt.datetime | None:
    if not text:
        return None
    folded = fold(text)
    day = _day(folded)
    if day is None:
        return None
    time = TIME.search(folded)
    hour, minute = (int(time[1]), int(time[2])) if time else (0, 0)
    try:
        return dt.datetime(*day, hour, minute)
    except ValueError:
        try:
            return dt.datetime(*day)
        except ValueError:
            return None


def _text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _filters(query: str | None, category: str | None, tag: str | None) -> list:
    conditions = []
    if query:
        text = func.lower(func.concat_ws(" ", *SEARCH_COLUMNS))
        searchable = func.translate(text, ACCENTED, PLAIN, type_=String)
        conditions += [searchable.contains(term, autoescape=True) for term in fold(query).split()]
    if category:
        conditions.append(NewsArticle.category == category)
    if tag:
        conditions.append(literal(tag) == any_(NewsArticle.tags))
    return conditions


def _published(date: str | None, date_listing: str | None) -> dt.datetime | None:
    return parse_news_date(date) or parse_news_date(date_listing)


def _newest_first(row) -> tuple:
    published = _published(row.date, row.date_listing)
    return (published is not None, published or dt.datetime.min, row.url)


def _item(row) -> dict:
    published = _published(row.date, row.date_listing)
    return {
        "id": row.id,
        "url": row.url,
        "title": _text(row.title) or _text(row.title_listing) or row.url,
        "published": published.date() if published else None,
        "date_text": _text(row.date) or _text(row.date_listing),
        "category": _text(row.category),
        "author": _text(row.author_listing),
        "lead": _text(row.lead) or _text(row.excerpt_listing),
        "image_url": _text(row.image_url),
        "tags": [tag for tag in row.tags or [] if tag],
    }


def _article_query():
    return select(func.md5(NewsArticle.url).label("id"), *NewsArticle.__table__.columns)


def list_news(
        engine: Engine,
        query: str | None = None,
        category: str | None = None,
        tag: str | None = None,
        limit: int = PAGE_SIZE,
        offset: int = 0,
    ) -> dict:
    conditions = _filters(query, category, tag)
    keys = select(NewsArticle.url, NewsArticle.date, NewsArticle.date_listing).where(*conditions)
    with engine.connect() as conn:
        ordered = sorted(conn.execute(keys), key=_newest_first, reverse=True)
        page = [row.url for row in ordered[offset:offset + limit]]
        rows = {row.url: row for row in conn.execute(_article_query().where(NewsArticle.url.in_(page)))}
    return {"total": len(ordered), "items": [_item(rows[url]) for url in page]}


def _counts(conn, column, limit: int | None = None) -> list[dict]:
    values = select(column.label("name")).subquery()
    query = (
        select(values.c.name, func.count().label("count"))
        .where(values.c.name.is_not(None), values.c.name != "")
        .group_by(values.c.name)
        .order_by(func.count().desc(), values.c.name)
        .limit(limit)
    )
    return [dict(row._mapping) for row in conn.execute(query)]


def news_filters(engine: Engine) -> dict:
    with engine.connect() as conn:
        return {
            "categories": _counts(conn, NewsArticle.category),
            "tags": _counts(conn, func.unnest(NewsArticle.tags), TOP_TAGS),
        }


def news_article(engine: Engine, article_id: str) -> dict | None:
    with engine.connect() as conn:
        row = conn.execute(_article_query().where(func.md5(NewsArticle.url) == article_id)).first()
    if row is None:
        return None
    paragraphs = [part.strip() for part in (row.body or "").split(PARAGRAPH_BREAK) if part.strip()]
    return {**_item(row), "paragraphs": paragraphs}
