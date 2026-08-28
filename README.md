# Casablanca Stock Exchange — data toolkit

Python utilities to collect and normalize market data for **Bourse de Casablanca** (Casablanca Stock Exchange): official daily PDF bulletins from the exchange's media site, structured DuckDB extracts, optional daily OHLCV history via TradingView, and scraped boursenews.ma / medias24.com news articles.

---

## What this project does

| Stage | Role |
|--------|------|
| **Download PDFs** | Fetches official French daily bulletins (`BCFR_YYYYMMDD`) from [Casablanca Bourse media](https://media.casablanca-bourse.com/), uploaded straight to object storage. |
| **Extract tables** | Parses those PDFs with `pdfplumber` and loads structured rows into a DuckDB warehouse (prices, transactions, index closes). |
| **TradingView OHLCV** *(optional)* | Pulls daily bars for listed symbols and indices using [`tvdatafeed`](https://github.com/rongardF/tvdatafeed), driven by an `info.csv` manifest, into two more DuckDB warehouses (stocks, indices). |
| **News scraping** | Scrapes boursenews.ma and medias24.com "Le Boursier" market articles and stores them, deduplicated by URL, in a DuckDB warehouse per source. |
| **Price normalization** | Rebuilds a clean, split/bonus-share-adjusted OHLCV table (with market-cap and dominance metrics) from the extracted daily bulletins into a `cse_prices.duckdb` warehouse. |
| **Fundamentals & KPIs** | Builds income statement/balance sheet/cash flow tables from TradingView financials, and derives fundamentals- and market-based KPIs (margins, returns, leverage, valuation multiples, dividend yield/payout) into a `fundamentals.duckdb` warehouse. |

The codebase encodes the exchange's naming conventions (listed companies, MASI family indices, sectors, segments) in `src/constants.py` so parsers can validate and align rows with official terminology.

---

## Project layout

```
.
├── src/
│   ├── constants.py            # domain data shared across every stage — see below
│   ├── scrape/
│   │   ├── scrape_cse.py          # downloads daily bulletin PDFs
│   │   ├── scrape_financials.py   # Selenium/TradingView financials JSON
│   │   ├── scrape_tv.py           # TradingView OHLCV history
│   │   ├── scrape_boursenews.py   # boursenews.ma news articles
│   │   └── scrape_leboursier.py   # medias24.com "Le Boursier" news articles
│   ├── extract/
│   │   ├── extract_daily.py       # parses bulletin PDFs into DuckDB fact tables
│   │   └── extract_financials.py  # parses TradingView financials JSON into DuckDB
│   ├── storage/
│   │   ├── client.py              # boto3 S3 client from .env
│   │   └── warehouse.py           # pull_warehouse()/push_warehouse() sync layer
│   └── transform/
│       ├── process_daily.py       # ProcessPrices — normalized OHLCV -> cse_prices.duckdb
│       └── process_financials.py  # ProcessFinancials — fundamentals/KPIs -> fundamentals.duckdb
├── tests/              # mirrors src/, mocked S3/HTTP — see CLAUDE.md's "Setup & commands"
├── .github/workflows/  # CI: lint + tests on push/PR to main
├── .env                # local secrets/config, gitignored — see .env.example
├── .env.example        # template for .env, committed
├── docker-compose.yml  # brings up the object storage backend, see "Storage backend" below
├── pyproject.toml      # dependencies and project metadata, managed with uv
├── requirements.txt    # plain pip-installable mirror of pyproject.toml's dependencies
├── CLAUDE.md           # guidance for Claude Code sessions working in this repo
└── README.md           # this file
```

- `src/constants.py` — bucket names, official asset name/ISIN change history, the current listed-asset roster, MASI index and sector names, PDF section-title strings parsers match against, and the industry-keyed financial statement column mappings `ProcessFinancials` selects from.
- `src/scrape/` — fetches raw source material and uploads it as-is to `cse-scraped`, except the two news scrapers, which parse listing/article pages inline and store the result directly as a DuckDB warehouse (no separate extract step for scraped HTML).
- `src/extract/` — parses raw PDFs/JSON with `pdfplumber`/`pandas` into typed DuckDB fact tables, idempotently (tracks what it's already ingested).
- `src/storage/` — the S3 client (`client.py`) and pull/push-warehouse sync layer (`warehouse.py`) every extract/scrape/transform script depends on.
- `src/transform/` — `ProcessPrices`/`ProcessFinancials` read a warehouse read-only, produce cleaned/joined DataFrames, and write their own derived warehouses back to `cse-ready`.

Full architecture notes (why each stage is shaped the way it is) live in `CLAUDE.md`.

---

## Local data directory

The `data/` directory is **gitignored**; create it locally. Typical layout after running the tools:

```
data/
├── raw/
│   ├── daily/     # *_daily_report.pdf — legacy local copies; scraper no longer writes here
│   ├── news/      # boursenews.json — legacy local copy; scrape_boursenews.py no longer writes here
│   └── ohlcv/
│       ├── info.csv   # columns: Exchange, Symbol, Type (stocks|indices), Asset, Sector, Sector_Abbreviation
│       ├── stocks/    # legacy per-symbol CSVs; scrape_tv.py no longer reads/writes here
│       └── indices/   # legacy per-symbol CSVs; scrape_tv.py no longer reads/writes here
├── warehouse/     # local DuckDB files, see below
└── database/      # buckets container's on-disk data, see below
```

Two more subdirectories, alongside `raw/`, hold local state that isn't Python-script-managed
input data:

- `data/warehouse/` — local DuckDB files, one per named warehouse, each synced to a bucket at
  the start/end of the script that owns it: `daily_bulletins.duckdb` ↔ `cse-extracted`,
  `tv_ohlcv.duckdb` / `cse_prices.duckdb` / `fundamentals.duckdb` ↔ `cse-ready`,
  `boursenews.duckdb` / `leboursier.duckdb` ↔ `cse-scraped` (under `news/`). See
  `src/storage/warehouse.py`.
- `data/database/` — the buckets container's own on-disk data (see "Storage backend" below).

Paths are defined in `src/constants.py`: `ROOT_PATH` is the repo root; everything else
(`data/raw/...`, `data/warehouse/...`) is built from it per-script rather than centralized in one
constant.

---

## Storage backend

The architecture stores raw bulletin PDFs and derived DuckDB warehouses in S3-compatible
object storage rather than plain local files, so they get versioning/integrity checks and are
portable to real S3 later with just a config change. This project uses
[**Silo**](https://silo.pgsty.com) (`pgsty/silo`) — a community-maintained, actively-updated
fork of MinIO — since MinIO's own Community Edition was discontinued/archived in early 2026.

### Bring it up

Copy `.env.example` to `.env` (gitignored) and fill in real values:

```bash
cp .env.example .env
```

```bash
BUCKETS_ROOT_USER=cse_admin
BUCKETS_ROOT_PASSWORD=<a long random password>
BUCKETS_ENDPOINT=http://localhost:9000
```

Then:

```bash
docker compose up -d
```

This starts two containers:

- **`buckets`** (container `cse-buckets`) — the object store itself. S3 API on
  `http://localhost:9000`, admin console on `http://localhost:9001` (log in with the
  credentials from `.env`).
- **`buckets-init`** (container `cse-buckets-init`) — a one-shot job that waits for `buckets`
  to be healthy, then creates the buckets below (each with versioning enabled) and exits.
  Safe to re-run — existing buckets are skipped, not recreated.

| Bucket | Holds |
|---|---|
| `cse-scraped` | Raw daily bulletin PDFs under `daily_bulletins/` (immutable source of truth), and `news/boursenews.duckdb` / `news/leboursier.duckdb` — scraped boursenews.ma / medias24.com articles. |
| `cse-extracted` | `daily_bulletins.duckdb` — structured-but-unvalidated tables extracted from the daily PDFs. |
| `cse-ready` | `tv_ohlcv.duckdb` (tables `fact_stock_ohlcv` and `fact_index_ohlcv`) and `info.csv` — TradingView OHLCV history and the symbol manifest that drives it; `cse_prices.duckdb` (table `fact_ohlcv`) — normalized daily OHLCV/market-cap/dominance metrics from `process_daily.py`. |

All are versioned for the same reason: an accidental overwrite or a bad pipeline run is
recoverable, not destructive. To add or rename a bucket later, edit the `for b in ...` list in
the `buckets-init` service's `entrypoint` in `docker-compose.yml`.

### Persistence

Data is bind-mounted to `./data/database` on disk (not an anonymous Docker volume), so:

- Stopping Docker, closing your laptop, or restarting later — your files are untouched.
- `docker compose down` (without `-v`) — same; the bind-mounted folder isn't part of what
  gets torn down.
- The only ways to lose data are deleting `./data/database` yourself, or running
  `docker compose down -v` (there's no named volume here to remove, but as a habit: don't).

Because it's a real folder on disk rather than a Docker-managed volume, it's straightforward
to back up (`rsync`, Time Machine, etc.) independently of Docker.

### Notes

- `src/storage/client.py`'s `get_client()` builds a boto3 `s3` client from `BUCKETS_ENDPOINT`,
  `BUCKETS_ROOT_USER`, and `BUCKETS_ROOT_PASSWORD` in `.env` — **all three are required, there's
  no default endpoint** (unlike the setup's first version, which defaulted to
  `http://localhost:9000`). Any script that needs to read or write a bucket should import
  `get_client()` from there rather than building its own client.
- Container env vars are still `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` — Silo kept MinIO's
  env var names and S3 protocol unchanged, only the image/binary name changed.
  `docker-compose.yml` maps `BUCKETS_ROOT_USER`/`BUCKETS_ROOT_PASSWORD` from `.env` onto those
  internally.
- `docker-compose.yml` pins `pgsty/silo` (not the older `pgsty/minio` image name) since that's
  the name receiving primary updates going forward.

---

## Usage

### 1. Download official PDFs (`src/scrape/scrape_cse.py`)

Attempts weekdays from the **first day of the current month** through today (skips weekends).

```bash
python -m src.scrape.scrape_cse
```

Requires the buckets container running (`docker compose up -d`) and a valid `.env` — PDFs are
uploaded straight to `cse-scraped/daily_bulletins/YYYY-MM-DD_daily_report.pdf`. Dates already in
the bucket are skipped.

### 2. Extract structured data from PDFs

**Daily bulletins** (`src/extract/extract_daily.py`) — reads PDFs from
`cse-scraped/daily_bulletins/` and loads rows into a DuckDB warehouse synced with
`cse-extracted`:

```bash
python -m src.extract.extract_daily
```

What it does, in order:

1. Downloads `cse-extracted/daily_bulletins.duckdb` to `data/warehouse/daily_bulletins.duckdb` if
   no local copy exists yet (so a fresh clone/machine picks up prior history instead of
   starting empty and re-extracting everything).
2. Lists every PDF under `cse-scraped/daily_bulletins/`, and skips any already recorded in the
   warehouse's `_ingested_daily` tracking table.
3. For each new PDF: downloads its bytes from the bucket and inserts rows into three tables —
   `fact_asset_ohlc`, `fact_asset_transactions`, `fact_index_close`.
4. If anything new was ingested, uploads the updated `daily_bulletins.duckdb` back to
   `cse-extracted`. Bucket versioning keeps the previous copy recoverable.

> **Note:** there's no parallel/multiprocess mode for the daily extractor. DuckDB is a
> single-writer embedded database — multiple processes can't safely insert into the same local
> `.duckdb` file concurrently. At this project's scale (a few thousand daily bulletins total),
> running sequentially is fine; PDF parsing and the network fetch dominate the time, not the
> DB insert.

### 3. TradingView OHLCV history (`src/scrape/scrape_tv.py`)

```bash
python -m src.scrape.scrape_tv
```

Reads `cse-ready/info.csv` straight from the bucket (columns: `Exchange`, `Symbol`, `Type`,
`Asset`, `Sector`, `Sector_Abbreviation` — `Type` is `stocks` or `indices`) to know which
symbols to pull — not the local `data/raw/ohlcv/info.csv` copy, so this always runs against
the shared canonical manifest, including on a machine that never had that file locally. Then:

1. Downloads `cse-ready/tv_ohlcv.duckdb` to `data/warehouse/` if no local copy exists yet.
2. For each symbol, pulls daily bars via `tvDatafeed` into whichever table matches its
   `Type` — `fact_stock_ohlcv` or `fact_index_ohlcv`, both shaped
   `(Symbol, Exchange, Asset, Time, Open, High, Low, Close, Volume)`. The first pull for a
   symbol requests `n_bars=5000`; later runs compute `n_bars` from the latest date already on
   file for that symbol, so only new trading days are fetched. Existing rows for any
   overlapping dates are deleted and reinserted rather than duplicated.
3. Uploads `tv_ohlcv.duckdb` back to `cse-ready` — only if at least one symbol actually got
   new rows this run.

If `cse-ready/info.csv` doesn't exist yet, this fails fast with a clear error. And since this
reads the bucket copy, editing your local `info.csv` has no effect on the next `scrape_tv.py`
run until it's re-uploaded to the bucket.

### 4. News scraping (`src/scrape/scrape_boursenews.py`)

```bash
python -m src.scrape.scrape_boursenews
```

Scrapes boursenews.ma's "marchés" article listing pages. Each run:

1. Downloads `cse-scraped/news/boursenews.duckdb` to `data/warehouse/boursenews.duckdb` if no
   local copy exists yet.
2. Reads every URL already in the warehouse's `articles` table.
3. Walks listing pages (bounded by `START_PAGE`/`END_PAGE`/`MAX_NEW_ARTICLES` at the bottom of
   the script, or all pages if `SCRAPE_ALL` is set), collecting article URLs not already stored.
4. Fetches the full text for each new URL and inserts one row per article into `articles`
   (`url` is the primary key — a URL that somehow fetches twice in the same run is deduplicated
   with `ON CONFLICT ... DO NOTHING`). A failed fetch is still inserted, with `error` set and
   the article-body fields left `NULL`, so it doesn't silently disappear.
5. Uploads `boursenews.duckdb` back to `cse-scraped/news/`.

### 5. News scraping (`src/scrape/scrape_leboursier.py`)

medias24.com sits behind a Cloudflare JS challenge, so — unlike `scrape_boursenews.py` — this
one can't use plain `requests` for the listing pages. It uses a hybrid approach instead:

- **Listing pages** (`https://medias24.com/categorie/leboursier/page/N/`) are loaded through a
  real Selenium/Chrome session (same stealth-flag setup as `scrape_financials.py`). Cloudflare's
  challenge only resolves on the *first* navigation of a fresh browser session — reusing one
  driver across multiple page loads gets the second navigation stuck on the challenge
  indefinitely — so each listing page load spins up and tears down its own short-lived driver.
- **Article bodies** are fetched from the WordPress REST API
  (`https://medias24.com/wp-json/wp/v2/posts/{id}`), which is *not* behind the Cloudflare
  challenge, via plain `requests` — far faster than loading every article page with Selenium.
  The numeric post id is parsed out of the article URL (`...-{id}/`).

```bash
python -m src.scrape.scrape_leboursier
```

Same overall flow as `scrape_boursenews.py` (pull `cse-scraped/news/leboursier.duckdb`, read
existing URLs, walk listing pages collecting new ones, fetch+insert, push back), with an
`articles` table shaped for what this source actually exposes: `post_id`, `category`, `excerpt`,
`body`, `image_url`, `tags` (from the REST API), plus `title_listing`/`date_listing`/
`excerpt_listing` captured from the listing card. There were **465 listing pages** (~13
articles/page, so roughly 6,000 articles) at the time this was written — set `SCRAPE_ALL = True`
at the bottom of the script for the first run to backfill all of them (expect it to take well
over an hour, given a fresh browser per listing page), then switch it back to `False` for daily
incremental runs, which only check the first few pages for anything new.

### 6. Price normalization (`src/transform/process_daily.py`)

```bash
python -m src.transform.process_daily
```

`ProcessPrices.get_ohlcv()` pulls `cse-extracted/daily_bulletins.duckdb` read-only and joins
prices with transactions, detects and backdates bonus-share events, normalizes prices for
par-value splits and bonus shares, and computes market-cap/turnover/dominance/spread metrics.
`save_ohlcv()` then writes the result as table `fact_ohlcv` in `cse-ready/cse_prices.duckdb` —
overwriting it (`CREATE OR REPLACE TABLE`) rather than appending, since the full history is
recomputed from `daily_bulletins.duckdb` on every run, not incrementally extended. Run this
daily, after `extract_daily.py`, so `cse_prices.duckdb` reflects the latest bulletin.

---

## Design notes

- **French PDF quirks**: Section titles are matched in normalized form (including duplicated-letter artifacts that sometimes appear in extracted text), so parsers stay robust across bulletin versions.
- **TLS**: The CSE downloader may use `verify=False` for HTTPS in line with common scraping setups; tighten this if you pin certificates in your environment.
