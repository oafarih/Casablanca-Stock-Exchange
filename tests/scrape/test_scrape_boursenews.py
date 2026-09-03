import duckdb
import responses

from src.scrape.scrape_boursenews import (
    ensure_articles_table,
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


def test_insert_articles_deduplicates_by_url():
    con = duckdb.connect(":memory:")
    ensure_articles_table(con)

    article = {"url": "https://boursenews.ma/a", "title": "A"}
    inserted_first = insert_articles(con, [article])
    inserted_second = insert_articles(con, [article])

    assert inserted_first == 1
    assert inserted_second == 0
    assert con.execute("SELECT COUNT(*) FROM articles").fetchone()[0] == 1
    con.close()


def test_existing_urls_returns_normalized_set():
    con = duckdb.connect(":memory:")
    ensure_articles_table(con)
    insert_articles(con, [{"url": "https://boursenews.ma/a/"}])
    assert existing_urls(con) == {"https://boursenews.ma/a"}
    con.close()


@responses.activate
def test_run_end_to_end_scrapes_new_articles_and_skips_known_ones(
        s3_client, warehouse_path, fixtures_dir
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

    run(
        s3_client,
        scrape_all_pages=False,
        max_new_articles=10,
        start_page=1,
        end_page=1,
        listing_delay=0,
        article_delay=0,
    )

    obj = s3_client.get_object(Bucket="cse-scraped", Key="news/boursenews.duckdb")
    assert obj["ContentLength"] > 0

    con = duckdb.connect(str(warehouse_path / "boursenews.duckdb"), read_only=True)
    count = con.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    con.close()
    assert count == 2
