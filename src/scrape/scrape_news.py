"""
Scrape Bourse News (boursenews.ma) marchés listings and full article pages.

Writes a single JSON array: one object per article with listing + article fields
merged. When limiting to N new articles, URLs already in that file are skipped.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from src.constants import DATA_PATH

BASE_URL = "https://boursenews.ma"
LIST_URL = "https://boursenews.ma/articles/marches/{page}"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
}


def normalize_url(url: str) -> str:
    if not url:
        return ""
    u = url.strip()
    while u.endswith("/"):
        u = u[:-1]
    return u


def existing_urls_from_articles(articles: list[dict]) -> set[str]:
    return {normalize_url(a["url"]) for a in articles if a.get("url")}


def load_articles_json(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def get_total_pages(session: requests.Session) -> int:
    r = session.get(LIST_URL.format(page=1), headers=HEADERS, timeout=15)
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
        url = href if href.startswith("http") else BASE_URL + href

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
    title_block = main_col.find("div", class_="text_article_la_une") if main_col else None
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
            image_url = src if src.startswith("http") else BASE_URL + src

    body = ""
    detail = main_col.find("div", class_="article_detail_description") if main_col else None
    if detail:
        for unwanted in detail.find_all("div"):
            unwanted.decompose()
        paragraphs = [
            p.get_text(strip=True) for p in detail.find_all("p") if p.get_text(strip=True)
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

        url = LIST_URL.format(page=page_num)
        print(f"[listing {idx}] page {page_num} … ", end="", flush=True)
        try:
            r = session.get(url, headers=HEADERS, timeout=15)
            r.encoding = "utf-8"
            r.raise_for_status()
        except requests.RequestException as exc:
            print(f"ERROR: {exc}")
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

        print(f"{len(rows)} rows, +{new_on_page} new (queue: {len(candidates)})")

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
        print(f"[article {i}/{total}] {url} … ", end="", flush=True)
        try:
            r = session.get(url, headers=HEADERS, timeout=15)
            r.encoding = "utf-8"
            r.raise_for_status()
        except requests.RequestException as exc:
            print(f"ERROR: {exc}")
            err = merge_listing_into_article({"url": url, "error": str(exc)}, row)
            results.append(err)
            if i < total:
                time.sleep(delay)
            continue

        article = parse_article(r.text, url)
        merged = merge_listing_into_article(article, row)
        results.append(merged)
        preview = article["title"][:60] if article.get("title") else "(no title)"
        print(f"OK [{preview}]")

        if i < total:
            time.sleep(delay)

    return results


def save_json(items: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def merge_saved_with_new(existing: list[dict], fetched: list[dict]) -> list[dict]:
    """Put newly fetched articles first; drop duplicates from existing by URL."""
    new_urls = {normalize_url(a["url"]) for a in fetched if a.get("url")}
    rest = [a for a in existing if normalize_url(a.get("url", "")) not in new_urls]
    return fetched + rest


def run(
    output: Path,
    *,
    scrape_all_pages: bool,
    max_new_articles: int | None,
    start_page: int,
    end_page: int | None,
    listing_delay: float,
    article_delay: float,
) -> None:
    if output.suffix.lower() != ".json":
        raise ValueError(f"output must be a .json path, got: {output}")
    existing = load_articles_json(output)
    have = existing_urls_from_articles(existing)
    session = requests.Session()

    print(f"Output: {output}")
    print(f"Already stored (by URL): {len(have)}")

    last_page = end_page
    if scrape_all_pages or last_page is None:
        print("Detecting pagination …")
        last_page = get_total_pages(session)
        print(f"Last listing page: {last_page}")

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
        print("No new articles to fetch (all URLs on listing run were already saved).")
        return

    print(f"\nFetching full text for {len(listings)} new article(s) …\n")
    fetched = scrape_full_for_listings(session, listings, delay=article_delay)
    merged = merge_saved_with_new(existing, fetched)
    save_json(merged, output)

    print(f"\nSaved {len(merged)} total ({len(fetched)} new this run) -> {output}")


if __name__ == "__main__":
    OUTPUT = DATA_PATH / "raw" / "news" / "boursenews.json"
    SCRAPE_ALL = False
    MAX_NEW_ARTICLES = 50
    START_PAGE = 1
    END_PAGE = 5
    LISTING_DELAY = 1.0
    ARTICLE_DELAY = 1.0

    run(
        output=OUTPUT,
        scrape_all_pages=SCRAPE_ALL,
        max_new_articles=None if SCRAPE_ALL else MAX_NEW_ARTICLES,
        start_page=START_PAGE,
        end_page=None if SCRAPE_ALL else END_PAGE,
        listing_delay=LISTING_DELAY,
        article_delay=ARTICLE_DELAY,
    )
