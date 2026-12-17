import pytest
import responses
from sqlalchemy import select

from app.db.models import IngestedArticle, NewsArticle
from app.db.ops import count_rows
from app.scrape.scrape_boursenews import (
    existing_urls,
    insert_articles,
    merge_listing_into_article,
    normalize_url,
    parse_article,
    parse_listing_page,
    run,
)


def test_parse_listing_page_extracts_rows(fixtures_dir):
    html = (fixtures_dir / "boursenews_listing.html").read_text(encoding="utf-8")
    rows = parse_listing_page(html)
    assert len(rows) == 2
    assert rows[0]["title_listing"] == "Afriquia Gaz publie ses résultats"
    assert rows[0]["author_listing"] == "Rédaction"
    assert rows[0]["url"] == "https://boursenews.ma/marches/afriquia-gaz-resultats-2025"
    assert rows[1]["url"] == "https://boursenews.ma/marches/attijariwafa-bank-dividende"


def test_parse_article_extracts_fields(fixtures_dir):
    html = (fixtures_dir / "boursenews_article.html").read_text(encoding="utf-8")
    article = parse_article(
        html, "https://boursenews.ma/marches/afriquia-gaz-resultats-2025"
    )
    assert article["category"] == "Marchés"
    assert article["title"] == "Afriquia Gaz publie ses résultats annuels"
    assert article["date"] == "12 janvier 2025"
    assert "hausse" in article["lead"]
    assert "Premier paragraphe" in article["body"]
    assert "Deuxième paragraphe" in article["body"]
    assert article["image_url"] == "https://boursenews.ma/images/afriquia-gaz.jpg"
    assert article["tags"] == ["Energie", "Gaz"]


def test_normalize_url_strips_trailing_slashes():
    assert normalize_url("https://boursenews.ma/x/") == "https://boursenews.ma/x"
    assert normalize_url("https://boursenews.ma/x") == "https://boursenews.ma/x"
    assert normalize_url("") == ""
    assert normalize_url(None) == ""


def test_merge_listing_into_article_adds_listing_fields():
    full = {"url": "u", "title": "Full title"}
    listing = {
        "title_listing": "Listing title",
        "date_listing": "d",
        "author_listing": "a",
        "excerpt": "e",
    }
    merged = merge_listing_into_article(full, listing)
    assert merged["title"] == "Full title"
    assert merged["title_listing"] == "Listing title"
    assert merged["excerpt_listing"] == "e"


def test_merge_listing_into_article_returns_full_when_no_listing():
    full = {"url": "u"}
    assert merge_listing_into_article(full, None) == full


@pytest.mark.postgres
def test_insert_articles_deduplicates_by_url(pg_engine):
    article = {"url": "https://boursenews.ma/a", "title": "A", "tags": ["x", "y"]}
    with pg_engine.begin() as conn:
        inserted_first = insert_articles(conn, [article])
        inserted_second = insert_articles(conn, [article, article])

    assert inserted_first == 1
    assert inserted_second == 0
    with pg_engine.connect() as conn:
        assert count_rows(conn, NewsArticle) == 1
        assert conn.execute(select(NewsArticle.tags)).scalar_one() == ["x", "y"]


def test_insert_articles_skips_empty_list():
    assert insert_articles(None, []) == 0


@pytest.mark.postgres
def test_existing_urls_returns_normalized_set(pg_engine):
    with pg_engine.begin() as conn:
        insert_articles(conn, [{"url": "https://boursenews.ma/a/"}])
        assert existing_urls(conn) == {"https://boursenews.ma/a"}


@pytest.mark.postgres
@responses.activate
def test_run_end_to_end_scrapes_new_articles_and_skips_known_ones(
        pg_engine, fixtures_dir
    ):
    listing_html = (fixtures_dir / "boursenews_listing.html").read_text(encoding="utf-8")
    article_html = (fixtures_dir / "boursenews_article.html").read_text(encoding="utf-8")

    responses.add(
        responses.GET,
        "https://boursenews.ma/articles/marches/1",
        body=listing_html,
        status=200,
    )
    responses.add(
        responses.GET,
        "https://boursenews.ma/marches/afriquia-gaz-resultats-2025",
        body=article_html,
        status=200,
    )
    responses.add(
        responses.GET,
        "https://boursenews.ma/marches/attijariwafa-bank-dividende",
        body=article_html,
        status=200,
    )

    with pg_engine.begin() as conn:
        insert_articles(
            conn, [{"url": "https://boursenews.ma/marches/attijariwafa-bank-dividende"}]
        )

    inserted = run(
        pg_engine,
        scrape_all_pages=False,
        max_new_articles=10,
        start_page=1,
        end_page=1,
        listing_delay=0,
        article_delay=0,
    )

    assert inserted == 1
    with pg_engine.connect() as conn:
        assert count_rows(conn, NewsArticle) == 2
        ingested = conn.execute(select(IngestedArticle.source_key)).scalars().all()
    assert ingested == ["https://boursenews.ma/marches/afriquia-gaz-resultats-2025"]
