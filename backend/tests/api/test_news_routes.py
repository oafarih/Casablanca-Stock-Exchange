import hashlib

import pytest
from sqlalchemy import insert

from app.db.models import NewsArticle

URL = "https://boursenews.ma/article/marches/afriquia"


def _seed(engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(NewsArticle),
            [
                {
                    "url": URL,
                    "category": "Marchés",
                    "title": "Afriquia Gaz publie ses résultats",
                    "date": "12 janvier 2025",
                    "body": "Premier paragraphe.\n\nDeuxième paragraphe.",
                    "tags": ["Energie"],
                },
                {
                    "url": "https://boursenews.ma/article/marches/attijari",
                    "category": "Marchés",
                    "title": "Attijariwafa bank verse un dividende",
                    "date": "13 janvier 2025",
                    "body": None,
                    "tags": ["Banques"],
                },
            ],
        )


@pytest.mark.postgres
def test_news_lists_filtered_pages(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/news", params={"q": "dividende", "limit": 1})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["title"] == "Attijariwafa bank verse un dividende"
    assert body["items"][0]["published"] == "2025-01-13"


@pytest.mark.postgres
def test_news_rejects_a_limit_over_the_maximum(client):
    assert client.get("/api/news", params={"limit": 101}).status_code == 422


@pytest.mark.postgres
def test_news_filters_lists_categories_and_tags(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/news/filters")

    assert response.status_code == 200
    assert response.json()["categories"] == [{"name": "Marchés", "count": 2}]


@pytest.mark.postgres
def test_news_article_by_id(client, pg_engine):
    _seed(pg_engine)

    response = client.get(f"/api/news/{hashlib.md5(URL.encode()).hexdigest()}")

    assert response.status_code == 200
    assert response.json()["paragraphs"] == ["Premier paragraphe.", "Deuxième paragraphe."]


@pytest.mark.postgres
def test_news_article_unknown_or_malformed_id(client, pg_engine):
    _seed(pg_engine)

    assert client.get(f"/api/news/{'0' * 32}").status_code == 404
    assert client.get("/api/news/not-an-id").status_code == 422
