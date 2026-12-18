from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import Engine

from app.api.deps import get_db_engine
from app.api.schemas import NewsArticleDetail, NewsFilters, NewsPage
from app.services import news

router = APIRouter(prefix="/news", tags=["news"])

DbEngine = Annotated[Engine, Depends(get_db_engine)]
NOT_FOUND = "Unknown article."
MAX_LIMIT = 100
ARTICLE_ID = r"^[0-9a-f]{32}$"


@router.get("")
def get_news(
        engine: DbEngine,
        q: str | None = None,
        category: str | None = None,
        tag: str | None = None,
        limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = news.PAGE_SIZE,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> NewsPage:
    return NewsPage(**news.list_news(engine, q, category, tag, limit, offset))


@router.get("/filters")
def get_news_filters(engine: DbEngine) -> NewsFilters:
    return NewsFilters(**news.news_filters(engine))


@router.get("/{article_id}")
def get_news_article(
        engine: DbEngine,
        article_id: Annotated[str, Path(pattern=ARTICLE_ID)],
    ) -> NewsArticleDetail:
    article = news.news_article(engine, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return NewsArticleDetail(**article)
