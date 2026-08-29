import logging
import re
import time

import duckdb
import pandas as pd
import requests
from bs4 import BeautifulSoup

from src.constants import BUCKET_SCRAPED, HEADERS_BOURSE_NEWS, ROOT_PATH
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import (
    ensure_ingested_table,
    mark_ingested,
    pull_warehouse,
    push_warehouse,
)

NEWS_WAREHOUSE_NAME = "boursenews"
NEWS_KEY = "news/boursenews.duckdb"
ARTICLES_TABLE = "articles"
INGESTED_ARTICLES_TABLE = "_ingested_articles"
ARTICLE_COLUMNS = [
    "url",
    "category",
    "title",
    "date",
    "lead",
    "body",
    "image_url",
    "tags",
    "title_listing",
    "date_listing",
    "author_listing",
    "excerpt_listing",
    "error",
]

logger = logging.getLogger(__name__)


def ensure_articles_table(con) -> None:
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {ARTICLES_TABLE} (
            url VARCHAR PRIMARY KEY,
            category VARCHAR,
            title VARCHAR,
            date VARCHAR,
            lead VARCHAR,
            body VARCHAR,
            image_url VARCHAR,
            tags VARCHAR[],
            title_listing VARCHAR,
            date_listing VARCHAR,
            author_listing VARCHAR,
            excerpt_listing VARCHAR,
            error VARCHAR
        )
    """)
    ensure_ingested_table(con, INGESTED_ARTICLES_TABLE)


def existing_urls(con) -> set[str]:
    rows = con.execute(f"SELECT url FROM {ARTICLES_TABLE}").fetchall()
    return {normalize_url(r[0]) for r in rows}


def normalize_article_record(article: dict) -> dict:
    return {col: article.get(col) for col in ARTICLE_COLUMNS}


def insert_articles(con, articles: list[dict]) -> int:
    if not articles:
        return 0
    rows = [normalize_article_record(a) for a in articles]
    df = pd.DataFrame(rows, columns=ARTICLE_COLUMNS)  # noqa: F841 (referenced by name in the SQL string below)
    before = con.execute(f"SELECT COUNT(*) FROM {ARTICLES_TABLE}").fetchone()[0]
    con.execute(
        f"INSERT INTO {ARTICLES_TABLE} SELECT * FROM df ON CONFLICT (url) DO NOTHING"
    )
    after = con.execute(f"SELECT COUNT(*) FROM {ARTICLES_TABLE}").fetchone()[0]
    return after - before


def normalize_url(url: str) -> str:
    if not url:
        return ""
    u = url.strip()
    while u.endswith("/"):
        u = u[:-1]
    return u


def get_total_pages(session: requests.Session) -> int:
    r = session.get(
        f"https://boursenews.ma/articles/marches/{1}",
        headers=HEADERS_BOURSE_NEWS,
        timeout=15,
    )
    r.encoding = "utf-8"
    soup = BeautifulSoup(r.text, "html.parser")
    pag = soup.find("ul", class_="pagination")
    if not pag:
        return 1
    links = pag.find_all("a")
    if not links:
        return 1
    last_link = links[-1]
    m = re.search(r"/(\d+)$", last_link.get("href", "") or "")
    return int(m.group(1)) if m else 1


def parse_listing_page(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    results: list[dict] = []

    for h3 in soup.find_all("h3"):
        link_tag = h3.find("a", href=True)
        if not link_tag:
            continue

        href = link_tag["href"]
        url = href if href.startswith("http") else "https://boursenews.ma" + href

        span = link_tag.find("span")
        date_raw = ""
        author = ""
        if span:
            b_tag = span.find("b", class_="par")
            author_raw = b_tag.get_text(strip=True) if b_tag else ""
            author = re.sub(r"^-\s*par\s*", "", author_raw, flags=re.IGNORECASE).strip()
            if b_tag:
                b_tag.extract()
            date_raw = span.get_text(strip=True)
            span.extract()

        title = link_tag.get_text(strip=True)

        parent = h3.parent
        p_tag = parent.find("p") if parent else None
        excerpt = p_tag.get_text(strip=True) if p_tag else ""

        results.append(
            {
                "title_listing": title,
                "date_listing": date_raw,
                "author_listing": author,
                "excerpt": excerpt,
                "url": url,
            }
        )

    return results


def parse_article(html: str, url: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    main_col = soup.find("div", class_="col-xs-12 col-sm-12 col-md-8 col-lg-8")

    category = ""
    cat_tag = main_col.find("h1", class_="titre_block") if main_col else None
    if cat_tag:
        category = cat_tag.get_text(strip=True)

    title = ""
    title_block = (
        main_col.find("div", class_="text_article_la_une") if main_col else None
    )
    if title_block:
        h2 = title_block.find("h2")
        if h2:
            title = h2.get_text(strip=True)

    date = ""
    if title_block:
        span = title_block.find("span")
        if span:
            date = span.get_text(strip=True)

    lead = ""
    mini_list = main_col.find("div", class_="mini_list") if main_col else None
    if mini_list:
        p = mini_list.find("p")
        if p:
            lead = p.get_text(strip=True)

    image_url = ""
    img_col = main_col.find("div", class_="col-lg-7") if main_col else None
    if img_col:
        img = img_col.find("img")
        if img:
            src = img.get("src", "")
            image_url = src if src.startswith("http") else "https://boursenews.ma" + src

    body = ""
    detail = (
        main_col.find("div", class_="article_detail_description") if main_col else None
    )
    if detail:
        for unwanted in detail.find_all("div"):
            unwanted.decompose()
        paragraphs = [
            p.get_text(strip=True)
            for p in detail.find_all("p")
            if p.get_text(strip=True)
        ]
        body = "\n\n".join(paragraphs)

    soup2 = BeautifulSoup(html, "html.parser")
    tags_div = soup2.find("div", class_="list_tages")
    tags = [a.get_text(strip=True) for a in tags_div.find_all("a")] if tags_div else []

    return {
        "url": url,
        "category": category,
        "title": title,
        "date": date,
        "lead": lead,
        "body": body,
        "image_url": image_url,
        "tags": tags,
    }


def merge_listing_into_article(full: dict, listing: dict | None) -> dict:
    """Single flat record: article page fields + listing-index fields."""
    if not listing:
        return full
    out = dict(full)
    out["title_listing"] = listing.get("title_listing", "")
    out["date_listing"] = listing.get("date_listing", "")
    out["author_listing"] = listing.get("author_listing", "")
    out["excerpt_listing"] = listing.get("excerpt", "")
    return out


def fetch_listing_candidates(
    session: requests.Session,
    *,
    start_page: int,
    last_page: int,
    skip_urls: set[str],
    max_new: int | None,
    delay: float,
) -> list[dict]:
    """
    Walk listing pages [start_page, last_page], return listing rows whose URL is not in skip_urls.

    If max_new is set, stop once that many candidates are queued (excluding skipped).
    """
    candidates: list[dict] = []
    hi = last_page + 1

    for idx, page_num in enumerate(range(start_page, hi), start=1):
        if max_new is not None and len(candidates) >= max_new:
            break

        url = f"https://boursenews.ma/articles/marches/{page_num}"
        try:
            r = session.get(url, headers=HEADERS_BOURSE_NEWS, timeout=15)
            r.encoding = "utf-8"
            r.raise_for_status()
        except requests.RequestException:
            logger.exception(f"[listing {idx}] page {page_num} failed")
            continue

        rows = parse_listing_page(r.text)
        new_on_page = 0
        for row in rows:
            nu = normalize_url(row["url"])
            if nu in skip_urls:
                continue
            candidates.append(row)
            new_on_page += 1
            if max_new is not None and len(candidates) >= max_new:
                break

        logger.debug(
            f"[listing {idx}] page {page_num}: {len(rows)} rows, "
            f"+{new_on_page} new (queue: {len(candidates)})"
        )

        if page_num < hi - 1:
            time.sleep(delay)

    return candidates


def scrape_full_for_listings(
    session: requests.Session,
    listings: list[dict],
    delay: float,
) -> list[dict]:
    results: list[dict] = []
    total = len(listings)

    for i, row in enumerate(listings, start=1):
        url = row["url"]
        try:
            r = session.get(url, headers=HEADERS_BOURSE_NEWS, timeout=15)
            r.encoding = "utf-8"
            r.raise_for_status()
        except requests.RequestException as exc:
            logger.exception(f"[article {i}/{total}] {url} failed")
            err = merge_listing_into_article({"url": url, "error": str(exc)}, row)
            results.append(err)
            if i < total:
                time.sleep(delay)
            continue

        article = parse_article(r.text, url)
        merged = merge_listing_into_article(article, row)
        results.append(merged)
        preview = article["title"][:60] if article.get("title") else "(no title)"
        logger.debug(f"[article {i}/{total}] {url}: OK [{preview}]")

        if i < total:
            time.sleep(delay)

    return results


def run(
    client,
    *,
    scrape_all_pages: bool,
    max_new_articles: int | None,
    start_page: int,
    end_page: int | None,
    listing_delay: float,
    article_delay: float,
) -> None:
    pull_warehouse(client, NEWS_WAREHOUSE_NAME, BUCKET_SCRAPED, key=NEWS_KEY)
    con = duckdb.connect(
        str(ROOT_PATH / "data" / "warehouse" / f"{NEWS_WAREHOUSE_NAME}.duckdb")
    )
    ensure_articles_table(con)

    have = existing_urls(con)
    session = requests.Session()

    logger.info(f"{len(have)} article(s) already ingested.")

    last_page = end_page
    if scrape_all_pages or last_page is None:
        logger.info("Detecting pagination …")
        last_page = get_total_pages(session)
        logger.info(f"Last listing page: {last_page}")

    assert last_page is not None

    max_queue = None if scrape_all_pages else max_new_articles
    listings = fetch_listing_candidates(
        session,
        start_page=start_page,
        last_page=last_page,
        skip_urls=have,
        max_new=max_queue,
        delay=listing_delay,
    )

    if not listings:
        logger.info(
            "No new articles to fetch (all URLs on listing run were already saved)."
        )
        con.close()
        return

    logger.info(f"Fetching full text for {len(listings)} new article(s) …")
    fetched = scrape_full_for_listings(session, listings, delay=article_delay)
    inserted = insert_articles(con, fetched)
    for row in fetched:
        mark_ingested(con, INGESTED_ARTICLES_TABLE, normalize_url(row["url"]))
    con.close()

    push_warehouse(client, NEWS_WAREHOUSE_NAME, BUCKET_SCRAPED, key=NEWS_KEY)
    logger.info(
        f"Inserted {inserted} new article(s), marked {len(fetched)} as ingested "
        f"-> {BUCKET_SCRAPED}/{NEWS_KEY}"
    )


def main() -> None:
    setup_logging("scrape_boursenews")
    SCRAPE_ALL = False
    MAX_NEW_ARTICLES = 100
    START_PAGE = 1
    END_PAGE = 10
    LISTING_DELAY = 1.0
    ARTICLE_DELAY = 1.0

    run(
        client=get_client(),
        scrape_all_pages=SCRAPE_ALL,
        max_new_articles=None if SCRAPE_ALL else MAX_NEW_ARTICLES,
        start_page=START_PAGE,
        end_page=None if SCRAPE_ALL else END_PAGE,
        listing_delay=LISTING_DELAY,
        article_delay=ARTICLE_DELAY,
    )


if __name__ == "__main__":
    main()
