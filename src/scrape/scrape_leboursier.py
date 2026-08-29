import logging
import re
import time

import duckdb
import pandas as pd
import requests
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

from src.constants import BUCKET_SCRAPED, HEADERS_MEDIAS24, ROOT_PATH
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import (
    ensure_ingested_table,
    mark_ingested,
    pull_warehouse,
    push_warehouse,
)

LEBOURSIER_WAREHOUSE_NAME = "leboursier"
LEBOURSIER_KEY = "news/leboursier.duckdb"
ARTICLES_TABLE = "articles"
INGESTED_ARTICLES_TABLE = "_ingested_articles"
ARTICLE_COLUMNS = [
    "url",
    "post_id",
    "category",
    "title",
    "date",
    "excerpt",
    "body",
    "image_url",
    "tags",
    "title_listing",
    "date_listing",
    "excerpt_listing",
    "error",
]

LISTING_URL_TMPL = "https://medias24.com/categorie/leboursier/page/{page}/"
REST_FIELDS = "id,date,link,title,excerpt,content,categories,tags,_links,_embedded"
REST_URL_TMPL = (
    "https://medias24.com/wp-json/wp/v2/posts/{id}?_embed=1&_fields=" + REST_FIELDS
)
POST_ID_RE = re.compile(r"-(\d+)/?$")

PAGE_LOAD_WAIT = 4.0

logger = logging.getLogger(__name__)


def ensure_articles_table(con) -> None:
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {ARTICLES_TABLE} (
            url VARCHAR PRIMARY KEY,
            post_id BIGINT,
            category VARCHAR,
            title VARCHAR,
            date VARCHAR,
            excerpt VARCHAR,
            body VARCHAR,
            image_url VARCHAR,
            tags VARCHAR[],
            title_listing VARCHAR,
            date_listing VARCHAR,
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


def setup_driver():
    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(f"user-agent={HEADERS_MEDIAS24['User-Agent']}")
    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()), options=options
    )
    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {
            "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        },
    )
    return driver


def _load_listing_html(page_num: int) -> str | None:
    """
    Fetch one listing page's rendered HTML.

    Cloudflare's JS challenge only resolves on the *first* navigation of a fresh browser
    session — reusing one driver across multiple page loads gets the second navigation stuck
    on the challenge indefinitely (verified). So each page load gets its own short-lived driver.
    """
    url = LISTING_URL_TMPL.format(page=page_num)
    driver = None
    for attempt in range(3):
        try:
            driver = setup_driver()
            break
        except WebDriverException:
            logger.exception(
                f"ERROR launching Chrome for {url}, attempt {attempt + 1}/3"
            )
            time.sleep(3)
    if driver is None:
        return None
    try:
        driver.get(url)
        time.sleep(PAGE_LOAD_WAIT)
        return driver.page_source
    except WebDriverException:
        logger.exception(f"ERROR loading {url}")
        return None
    finally:
        driver.quit()


def parse_total_pages(html: str) -> int:
    if not html:
        return 1
    soup = BeautifulSoup(html, "html.parser")
    pag = soup.find("div", class_="pagination")
    if not pag:
        return 1
    nums = [
        int(a.get_text(strip=True))
        for a in pag.find_all("a", class_="page-numbers")
        if a.get_text(strip=True).isdigit()
    ]
    return max(nums) if nums else 1


def get_total_pages() -> int:
    html = _load_listing_html(1)
    return parse_total_pages(html)


def parse_listing_page(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    results: list[dict] = []

    home_actus = soup.find("div", class_="home-actus")
    if not home_actus:
        return results

    cards = []
    hero = home_actus.find("div", class_="second-block")
    if hero:
        cards.append(hero)
    recent = home_actus.find("div", class_="recent-post")
    if recent:
        cards.extend(recent.find_all("div", class_="recent-post-info", recursive=False))

    for card in cards:
        h1 = card.find("h1")
        link_tag = h1.find("a", href=True) if h1 else None
        if not link_tag:
            continue

        date_tag = card.find("span", class_="date-post")
        date_listing = date_tag.get_text(strip=True) if date_tag else ""

        desc = card.find("div", class_="description-actus-image") or card.find(
            "div", class_="description-recent"
        )
        excerpt_listing = desc.get_text(strip=True) if desc else ""

        results.append(
            {
                "title_listing": link_tag.get_text(strip=True),
                "date_listing": date_listing,
                "excerpt_listing": excerpt_listing,
                "url": link_tag["href"],
            }
        )

    return results


def fetch_listing_candidates(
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

        html = _load_listing_html(page_num)
        if html is None:
            logger.warning(f"[listing {idx}] page {page_num} failed to load, skipping")
            continue

        rows = parse_listing_page(html)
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


def extract_post_id(url: str) -> int | None:
    m = POST_ID_RE.search(url.rstrip("/"))
    return int(m.group(1)) if m else None


def _strip_html_to_text(html: str) -> str:
    soup = BeautifulSoup(html or "", "html.parser")
    for unwanted in soup.find_all(["div", "script", "style"]):
        unwanted.decompose()
    paragraphs = [
        p.get_text(strip=True) for p in soup.find_all("p") if p.get_text(strip=True)
    ]
    return "\n\n".join(paragraphs)


def parse_article(data: dict) -> dict:
    categories = data.get("categories") or []
    first_cat = categories[0] if categories else None
    category = first_cat.get("name", "") if isinstance(first_cat, dict) else ""

    embedded = data.get("_embedded", {}) or {}
    media = embedded.get("wp:featuredmedia") or []
    image_url = media[0].get("source_url", "") if media else ""

    tag_names = [
        term.get("name", "")
        for group in (embedded.get("wp:term") or [])
        for term in group
        if term.get("taxonomy") == "post_tag"
    ]

    return {
        "url": data.get("link", ""),
        "post_id": data.get("id"),
        "category": category,
        "title": (data.get("title") or {}).get("rendered", ""),
        "date": data.get("date", ""),
        "excerpt": _strip_html_to_text((data.get("excerpt") or {}).get("rendered", "")),
        "body": _strip_html_to_text((data.get("content") or {}).get("rendered", "")),
        "image_url": image_url,
        "tags": tag_names,
    }


def merge_listing_into_article(full: dict, listing: dict | None) -> dict:
    """Single flat record: article fields + listing-index fields."""
    if not listing:
        return full
    out = dict(full)
    out["title_listing"] = listing.get("title_listing", "")
    out["date_listing"] = listing.get("date_listing", "")
    out["excerpt_listing"] = listing.get("excerpt_listing", "")
    return out


def fetch_full_for_listings(
    session: requests.Session,
    listings: list[dict],
    delay: float,
) -> list[dict]:
    results: list[dict] = []
    total = len(listings)

    for i, row in enumerate(listings, start=1):
        url = row["url"]
        post_id = extract_post_id(url)

        if post_id is None:
            logger.warning(
                f"[article {i}/{total}] {url}: could not extract post id from URL"
            )
            err = merge_listing_into_article(
                {"url": url, "error": "could not extract post id from URL"}, row
            )
            results.append(err)
            if i < total:
                time.sleep(delay)
            continue

        try:
            r = session.get(
                REST_URL_TMPL.format(id=post_id), headers=HEADERS_MEDIAS24, timeout=15
            )
            r.raise_for_status()
            data = r.json()
        except (requests.RequestException, ValueError) as exc:
            logger.exception(f"[article {i}/{total}] {url} failed")
            err = merge_listing_into_article({"url": url, "error": str(exc)}, row)
            results.append(err)
            if i < total:
                time.sleep(delay)
            continue

        article = parse_article(data)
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
    pull_warehouse(
        client, LEBOURSIER_WAREHOUSE_NAME, BUCKET_SCRAPED, key=LEBOURSIER_KEY
    )
    con = duckdb.connect(
        str(ROOT_PATH / "data" / "warehouse" / f"{LEBOURSIER_WAREHOUSE_NAME}.duckdb")
    )
    ensure_articles_table(con)

    have = existing_urls(con)
    logger.info(f"{len(have)} article(s) already ingested.")

    last_page = end_page
    if scrape_all_pages or last_page is None:
        logger.info("Detecting pagination …")
        last_page = get_total_pages()
        logger.info(f"Last listing page: {last_page}")

    assert last_page is not None

    max_queue = None if scrape_all_pages else max_new_articles
    listings = fetch_listing_candidates(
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
    session = requests.Session()
    fetched = fetch_full_for_listings(session, listings, delay=article_delay)
    inserted = insert_articles(con, fetched)
    for row in fetched:
        mark_ingested(con, INGESTED_ARTICLES_TABLE, normalize_url(row["url"]))
    con.close()

    push_warehouse(
        client, LEBOURSIER_WAREHOUSE_NAME, BUCKET_SCRAPED, key=LEBOURSIER_KEY
    )
    logger.info(
        f"Inserted {inserted} new article(s), marked {len(fetched)} as ingested "
        f"-> {BUCKET_SCRAPED}/{LEBOURSIER_KEY}"
    )


def main() -> None:
    setup_logging("scrape_leboursier")
    SCRAPE_ALL = False
    MAX_NEW_ARTICLES = 130
    START_PAGE = 1
    END_PAGE = 10
    LISTING_DELAY = 1.5
    ARTICLE_DELAY = 0.5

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
