import datetime as dt
import hashlib

import pytest
from sqlalchemy import insert

from app.db.models import NewsArticle
from app.services.news import list_news, news_article, news_filters, parse_news_date


def _article(url, **fields) -> dict:
    row = {
        "url": url,
        "category": "Marchés",
        "title": None,
        "date": None,
        "lead": None,
        "body": None,
        "image_url": None,
        "tags": [],
        "title_listing": None,
        "date_listing": None,
        "author_listing": None,
        "excerpt_listing": None,
        "error": None,
    }
    return {**row, **fields}


def _seed(engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(NewsArticle),
            [
                _article(
                    "https://boursenews.ma/article/marches/afriquia",
                    title="Afriquia Gaz publie ses résultats",
                    date="12 janvier 2025",
                    lead="Hausse du chiffre d'affaires.",
                    body="Premier paragraphe.\n\nDeuxième paragraphe.",
                    image_url="https://boursenews.ma/images/a.jpg",
                    tags=["Energie", "Résultats"],
                    author_listing="Rédaction",
                ),
                _article(
                    "https://boursenews.ma/article/marches/attijari",
                    title="Attijariwafa bank verse un dividende de 100%",
                    date="13 janvier 2025 à 09h15",
                    body="Le conseil a validé la distribution.",
                    tags=["Banques", "Résultats"],
                ),
                _article(
                    "https://boursenews.ma/article/marches/listing-only",
                    category="",
                    title_listing="Titre de la liste",
                    date_listing="14 janvier 2025",
                    excerpt_listing="Résumé de la liste.",
                    error="503 Server Error",
                ),
                _article(
                    "https://boursenews.ma/article/analyses/sans-date",
                    category="Analyses",
                    title="Article sans date",
                    date="hier",
                    tags=["Banques"],
                ),
            ],
        )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("12 janvier 2025", dt.datetime(2025, 1, 12)),
        ("1er février 2024 à 10h30", dt.datetime(2024, 2, 1, 10, 30)),
        ("Lundi 3 Août 2020", dt.datetime(2020, 8, 3)),
        ("12 janv. 2025", dt.datetime(2025, 1, 12)),
        ("12 DÉCEMBRE 2026 - 14:05", dt.datetime(2026, 12, 12, 14, 5)),
        ("12/01/2025", dt.datetime(2025, 1, 12)),
        ("2025-01-12", dt.datetime(2025, 1, 12)),
        ("12 janvier 2025 à 25h00", dt.datetime(2025, 1, 12)),
        ("31 février 2024", None),
        ("hier", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_news_date_reads_french_dates(text, expected):
    assert parse_news_date(text) == expected


@pytest.mark.postgres
def test_list_news_is_newest_first_with_undated_articles_last(pg_engine):
    _seed(pg_engine)

    page = list_news(pg_engine)

    assert page["total"] == 4
    assert [item["url"].rsplit("/", 1)[1] for item in page["items"]] == [
        "listing-only",
        "attijari",
        "afriquia",
        "sans-date",
    ]
    assert page["items"][3]["published"] is None
    assert page["items"][3]["date_text"] == "hier"


@pytest.mark.postgres
def test_list_news_falls_back_to_the_listing_fields(pg_engine):
    _seed(pg_engine)

    listing_only = list_news(pg_engine)["items"][0]

    assert listing_only["title"] == "Titre de la liste"
    assert listing_only["published"] == dt.date(2025, 1, 14)
    assert listing_only["lead"] == "Résumé de la liste."
    assert listing_only["category"] is None
    assert listing_only["id"] == hashlib.md5(listing_only["url"].encode()).hexdigest()


@pytest.mark.postgres
def test_list_news_pages_through_the_results(pg_engine):
    _seed(pg_engine)

    page = list_news(pg_engine, limit=2, offset=1)

    assert page["total"] == 4
    assert [item["title"] for item in page["items"]] == [
        "Attijariwafa bank verse un dividende de 100%",
        "Afriquia Gaz publie ses résultats",
    ]


@pytest.mark.postgres
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("resultats", ["Afriquia Gaz publie ses résultats"]),
        ("RÉSUMÉ liste", ["Titre de la liste"]),
        ("conseil distribution", ["Attijariwafa bank verse un dividende de 100%"]),
        ("100%", ["Attijariwafa bank verse un dividende de 100%"]),
        ("0%", ["Attijariwafa bank verse un dividende de 100%"]),
        ("_", []),
        ("introuvable", []),
    ],
)
def test_list_news_searches_titles_leads_and_bodies_ignoring_accents(pg_engine, query, expected):
    _seed(pg_engine)

    assert [item["title"] for item in list_news(pg_engine, query=query)["items"]] == expected


@pytest.mark.postgres
def test_list_news_filters_by_category_and_tag(pg_engine):
    _seed(pg_engine)

    by_category = list_news(pg_engine, category="Analyses")
    by_tag = list_news(pg_engine, tag="Résultats")
    both = list_news(pg_engine, category="Marchés", tag="Banques")

    assert [item["title"] for item in by_category["items"]] == ["Article sans date"]
    assert by_tag["total"] == 2
    assert [item["title"] for item in both["items"]] == ["Attijariwafa bank verse un dividende de 100%"]


@pytest.mark.postgres
def test_news_filters_count_categories_and_tags(pg_engine):
    _seed(pg_engine)

    filters = news_filters(pg_engine)

    assert filters["categories"] == [{"name": "Marchés", "count": 2}, {"name": "Analyses", "count": 1}]
    assert filters["tags"] == [
        {"name": "Banques", "count": 2},
        {"name": "Résultats", "count": 2},
        {"name": "Energie", "count": 1},
    ]


@pytest.mark.postgres
def test_news_article_splits_the_body_into_paragraphs(pg_engine):
    _seed(pg_engine)
    url = "https://boursenews.ma/article/marches/afriquia"

    article = news_article(pg_engine, hashlib.md5(url.encode()).hexdigest())

    assert article["title"] == "Afriquia Gaz publie ses résultats"
    assert article["author"] == "Rédaction"
    assert article["tags"] == ["Energie", "Résultats"]
    assert article["paragraphs"] == ["Premier paragraphe.", "Deuxième paragraphe."]


@pytest.mark.postgres
def test_news_article_returns_none_for_an_unknown_id(pg_engine):
    _seed(pg_engine)

    assert news_article(pg_engine, "0" * 32) is None
