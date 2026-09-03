import json

import duckdb
import requests
import responses
from responses import matchers

import src.scrape.scrape_leboursier as scrape_leboursier_module
from src.scrape.scrape_leboursier import (
    ensure_articles_table,
    existing_urls,
    extract_slug,
    fetch_full_for_listings,
    fetch_listing_candidates,
    insert_articles,
    merge_listing_into_article,
    normalize_url,
    parse_article,
    parse_listing_page,
    parse_total_pages,
    run,
)


def test_parse_listing_page_extracts_hero_and_recent_posts(fixtures_dir):
    html = (fixtures_dir / "leboursier_listing.html").read_text(encoding="utf-8")
    rows = parse_listing_page(html)
    assert len(rows) == 2
    assert rows[0]["title_listing"] == "Attijariwafa Bank publie ses résultats"
    assert rows[0]["url"].endswith("123456/")
    assert rows[1]["title_listing"] == "BCP annonce son dividende"


def test_parse_listing_page_returns_empty_without_home_actus():
    assert parse_listing_page("<html><body>nothing here</body></html>") == []


def test_parse_listing_page_skips_cards_without_a_link():
    html = """
    <div class="home-actus">
      <div class="second-block">
        <h1>No link here</h1>
        <span class="date-post">12 janvier 2025</span>
      </div>
    </div>
    """
    assert parse_listing_page(html) == []


def test_extract_slug_returns_last_path_segment():
    url = "https://medias24.com/2025/01/12/attijariwafa-bank-resultats-2025-123456/"
    assert extract_slug(url) == "attijariwafa-bank-resultats-2025-123456"


def test_extract_slug_returns_none_for_url_without_path():
    assert extract_slug("https://medias24.com/") is None


def test_parse_article_extracts_fields_from_rest_payload(fixtures_dir):
    data = json.loads((fixtures_dir / "leboursier_post.json").read_text(encoding="utf-8"))
    article = parse_article(data)
    assert article["post_id"] == 123456
    assert article["category"] == "Le Boursier"
    assert article["title"] == "Attijariwafa Bank publie ses résultats"
    assert "Premier paragraphe" in article["body"]
    assert "Deuxième paragraphe" in article["body"]
    assert article["image_url"] == "https://medias24.com/images/attijariwafa.jpg"
    assert article["tags"] == ["Banques", "Bourse"]


def test_normalize_url_strips_trailing_slashes():
    assert normalize_url("https://medias24.com/x/") == "https://medias24.com/x"
    assert normalize_url(None) == ""


def test_merge_listing_into_article_adds_listing_fields():
    full = {"url": "u", "title": "Full title"}
    listing = {
        "title_listing": "Listing title",
        "date_listing": "d",
        "excerpt_listing": "e",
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
    article = {"url": "https://medias24.com/a", "post_id": 1}
    assert insert_articles(con, [article]) == 1
    assert insert_articles(con, [article]) == 0
    con.close()


def test_insert_articles_returns_zero_for_empty_list():
    con = duckdb.connect(":memory:")
    ensure_articles_table(con)
    assert insert_articles(con, []) == 0
    con.close()


def test_existing_urls_returns_normalized_set():
    con = duckdb.connect(":memory:")
    ensure_articles_table(con)
    insert_articles(con, [{"url": "https://medias24.com/a/"}])
    assert existing_urls(con) == {"https://medias24.com/a"}
    con.close()


def test_parse_total_pages_finds_max_page_number():
    html = """
    <div class="pagination">
      <a class="page-numbers">1</a>
      <a class="page-numbers">2</a>
      <a class="page-numbers">15</a>
      <a class="page-numbers next">Next</a>
    </div>
    """
    assert parse_total_pages(html) == 15


def test_parse_total_pages_defaults_to_one_without_pagination():
    assert parse_total_pages("<html><body>no pagination here</body></html>") == 1


def test_parse_total_pages_defaults_to_one_for_empty_html():
    assert parse_total_pages("") == 1
    assert parse_total_pages(None) == 1


def test_fetch_listing_candidates_paginates_and_dedupes(monkeypatch, fixtures_dir):
    html = (fixtures_dir / "leboursier_listing.html").read_text(encoding="utf-8")
    monkeypatch.setattr(
        scrape_leboursier_module, "_load_listing_html", lambda page_num: html
    )

    skip_urls = {
        "https://medias24.com/2025/01/12/attijariwafa-bank-resultats-2025-123456"
    }
    candidates = fetch_listing_candidates(
        start_page=1, last_page=2, skip_urls=skip_urls, max_new=None, delay=0
    )

    urls = {c["url"] for c in candidates}
    assert len(candidates) == 2
    assert "https://medias24.com/2025/01/13/bcp-dividende-2025-654321/" in urls
    assert all("attijariwafa" not in u for u in urls)


def test_fetch_listing_candidates_stops_at_max_new(monkeypatch, fixtures_dir):
    html = (fixtures_dir / "leboursier_listing.html").read_text(encoding="utf-8")
    calls = []

    def fake_load(page_num):
        calls.append(page_num)
        return html

    monkeypatch.setattr(scrape_leboursier_module, "_load_listing_html", fake_load)

    candidates = fetch_listing_candidates(
        start_page=1, last_page=3, skip_urls=set(), max_new=2, delay=0
    )

    assert len(candidates) == 2
    assert calls == [1]


def test_fetch_listing_candidates_skips_pages_that_fail_to_load(
        monkeypatch, fixtures_dir
    ):
    html = (fixtures_dir / "leboursier_listing.html").read_text(encoding="utf-8")
    pages = {1: None, 2: html}
    monkeypatch.setattr(
        scrape_leboursier_module,
        "_load_listing_html",
        lambda page_num: pages.get(page_num),
    )

    candidates = fetch_listing_candidates(
        start_page=1, last_page=2, skip_urls=set(), max_new=None, delay=0
    )

    assert len(candidates) == 2


@responses.activate
def test_fetch_full_for_listings_uses_wp_rest_api(fixtures_dir):
    post_data = json.loads((fixtures_dir / "leboursier_post.json").read_text(encoding="utf-8"))
    responses.add(
        responses.GET,
        "https://medias24.com/wp-json/wp/v2/posts",
        json=[post_data],
        status=200,
        match=[
            matchers.query_param_matcher(
                {"slug": "attijariwafa-bank-resultats-2025-123456"}, strict_match=False
            )
        ],
    )

    listings = [
        {
            "url": "https://medias24.com/2025/01/12/attijariwafa-bank-resultats-2025-123456/",
            "title_listing": "Attijariwafa Bank publie ses résultats",
            "date_listing": "12 janvier 2025",
            "excerpt_listing": "Le groupe bancaire annonce une croissance de 10%.",
        }
    ]

    session = requests.Session()
    results = fetch_full_for_listings(session, listings, delay=0)

    assert len(results) == 1
    assert results[0]["post_id"] == 123456
    assert results[0]["title_listing"] == "Attijariwafa Bank publie ses résultats"
    assert results[0]["title"] == "Attijariwafa Bank publie ses résultats"


@responses.activate
def test_fetch_full_for_listings_records_error_when_slug_missing():
    listings = [{"url": "https://medias24.com/", "title_listing": "x"}]
    session = requests.Session()
    results = fetch_full_for_listings(session, listings, delay=0)

    assert len(results) == 1
    assert results[0]["error"] == "could not extract slug from URL"


@responses.activate
def test_fetch_full_for_listings_records_error_when_slug_not_found():
    responses.add(
        responses.GET,
        "https://medias24.com/wp-json/wp/v2/posts",
        json=[],
        status=200,
    )
    listings = [{"url": "https://medias24.com/some-slug/"}]
    session = requests.Session()
    results = fetch_full_for_listings(session, listings, delay=0)

    assert len(results) == 1
    assert results[0]["error"] == "no post found for slug 'some-slug'"


@responses.activate
def test_fetch_full_for_listings_records_error_on_http_failure():
    responses.add(
        responses.GET, "https://medias24.com/wp-json/wp/v2/posts", status=500
    )
    listings = [{"url": "https://medias24.com/x-123456/"}]
    session = requests.Session()
    results = fetch_full_for_listings(session, listings, delay=0)

    assert len(results) == 1
    assert results[0]["error"]


@responses.activate
def test_fetch_full_for_listings_sleeps_between_articles_but_not_after_the_last(
        fixtures_dir, monkeypatch
    ):
    post_data = json.loads((fixtures_dir / "leboursier_post.json").read_text(encoding="utf-8"))
    responses.add(
        responses.GET,
        "https://medias24.com/wp-json/wp/v2/posts",
        json=[post_data],
        status=200,
    )

    sleep_calls = []
    monkeypatch.setattr(
        scrape_leboursier_module.time, "sleep", lambda s: sleep_calls.append(s)
    )

    listings = [
        {"url": "https://medias24.com/x-111/"},
        {"url": "https://medias24.com/y-222/"},
    ]
    session = requests.Session()
    results = fetch_full_for_listings(session, listings, delay=0.5)

    assert len(results) == 2
    assert sleep_calls == [0.5]


@responses.activate
def test_fetch_full_for_listings_sleeps_after_error_when_not_last(
        fixtures_dir, monkeypatch
    ):
    post_data = json.loads((fixtures_dir / "leboursier_post.json").read_text(encoding="utf-8"))
    responses.add(
        responses.GET, "https://medias24.com/wp-json/wp/v2/posts", status=500
    )
    responses.add(
        responses.GET,
        "https://medias24.com/wp-json/wp/v2/posts",
        json=[post_data],
        status=200,
    )

    sleep_calls = []
    monkeypatch.setattr(
        scrape_leboursier_module.time, "sleep", lambda s: sleep_calls.append(s)
    )

    listings = [
        {"url": "https://medias24.com/"},
        {"url": "https://medias24.com/x-222/"},
        {"url": "https://medias24.com/y-333/"},
    ]
    session = requests.Session()
    results = fetch_full_for_listings(session, listings, delay=0.25)

    assert len(results) == 3
    assert results[0]["error"] == "could not extract slug from URL"
    assert results[1]["error"]
    assert "title" in results[2]
    assert sleep_calls == [0.25, 0.25]


@responses.activate
def test_run_end_to_end_scrapes_new_articles_and_skips_known_ones(
        s3_client, warehouse_path, fixtures_dir, monkeypatch
    ):
    listing_html = (fixtures_dir / "leboursier_listing.html").read_text(encoding="utf-8")
    post_data = json.loads((fixtures_dir / "leboursier_post.json").read_text(encoding="utf-8"))

    monkeypatch.setattr(
        scrape_leboursier_module, "_load_listing_html", lambda page_num: listing_html
    )

    responses.add(
        responses.GET,
        "https://medias24.com/wp-json/wp/v2/posts",
        json=[post_data],
        status=200,
        match=[
            matchers.query_param_matcher(
                {"slug": "attijariwafa-bank-resultats-2025-123456"}, strict_match=False
            )
        ],
    )
    responses.add(
        responses.GET,
        "https://medias24.com/wp-json/wp/v2/posts",
        json=[
            {
                **post_data,
                "id": 654321,
                "link": "https://medias24.com/2025/01/13/bcp-dividende-2025-654321/",
            }
        ],
        status=200,
        match=[
            matchers.query_param_matcher(
                {"slug": "bcp-dividende-2025-654321"}, strict_match=False
            )
        ],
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

    obj = s3_client.get_object(Bucket="cse-scraped", Key="news/leboursier.duckdb")
    assert obj["ContentLength"] > 0

    con = duckdb.connect(str(warehouse_path / "leboursier.duckdb"), read_only=True)
    count = con.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    con.close()
    assert count == 2


def test_run_auto_detects_last_page_when_end_page_is_none(
        s3_client, warehouse_path, monkeypatch
    ):
    monkeypatch.setattr(scrape_leboursier_module, "get_total_pages", lambda: 3)
    monkeypatch.setattr(
        scrape_leboursier_module, "fetch_listing_candidates", lambda **kwargs: []
    )

    run(
        s3_client,
        scrape_all_pages=False,
        max_new_articles=10,
        start_page=1,
        end_page=None,
        listing_delay=0,
        article_delay=0,
    )

    con = duckdb.connect(str(warehouse_path / "leboursier.duckdb"), read_only=True)
    count = con.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    con.close()
    assert count == 0


def test_run_returns_early_without_pushing_when_no_new_listings(
        s3_client, warehouse_path, monkeypatch
    ):
    monkeypatch.setattr(
        scrape_leboursier_module, "_load_listing_html", lambda page_num: ""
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

    listing = s3_client.list_objects_v2(Bucket="cse-scraped")
    assert listing.get("KeyCount", 0) == 0
