# Casablanca Stock Exchange — data toolkit

Python backend that collects and normalizes market data for **Bourse de Casablanca** (Casablanca Stock Exchange): official daily PDF bulletins from the exchange's site, extracted into PostgreSQL along with scraped boursenews.ma news articles and a derived, normalized market table.

> **Restructure in progress.** The project is moving to a frontend → backend → database design (React frontend, FastAPI backend with an ingestion worker, PostgreSQL). Done so far: the code moved into `backend/`, every pipeline script reads and writes PostgreSQL, raw bulletin PDFs live in a local folder, a small scheduler worker runs the pipeline (object storage and Dagster are gone), and a FastAPI read API feeds a React frontend with the market overview, the asset list, a page per asset, the sectors, the indices and the news, which together cover every chart of the old dashboard. Next: the fundamentals pipeline with its labeling page.

---

## What this project does

| Stage | Role |
|--------|------|
| **Download PDFs** | Fetches official French daily bulletins (`BCFR_YYYYMMDD`) from the exchange's site into `data/raw/reports/`. |
| **Extract tables** | Parses those PDFs with `pdfplumber` and loads structured rows into Postgres (`bulletin_prices`, `bulletin_transactions`, `bulletin_index`). |
| **News scraping** | Scrapes boursenews.ma market articles into `news_articles`, deduplicated by URL. |
| **Market holidays** | Scrapes the exchange's current-year holiday calendar (fixed and lunar dates, confirmation status) into `holidays`, driving which dates the daily job skips — runs monthly. |
| **Market normalization** | Rebuilds a clean, split/bonus-share-adjusted OHLCV table (with market-cap and dominance metrics) and normalized transactions from the extracted bulletins into `market_daily` and `market_orders`, and lists the corporate actions it found in `corporate_actions`. |

The codebase encodes the exchange's naming conventions (listed companies, MASI family indices, sectors, segments) in `backend/app/constants.py` so parsers can validate and align rows with official terminology.

---

## Project layout

```
.
├── backend/
│   ├── app/
│   │   ├── constants.py            # domain data shared across every stage, plus RAW_PATH
│   │   ├── log.py                  # @logged decorator (loguru), see "Logging"
│   │   ├── worker.py               # scheduler that runs the pipeline, see "Worker"
│   │   ├── api/
│   │   │   ├── main.py                # FastAPI app, routes under /api, see "API"
│   │   │   ├── deps.py                # shared engine dependency
│   │   │   ├── schemas.py             # Pydantic response models
│   │   │   └── routes/                # one module per area (market, ...)
│   │   ├── services/                  # queries and calculations the routes call
│   │   ├── db/
│   │   │   ├── models.py              # SQLAlchemy models, see "Database"
│   │   │   ├── session.py             # engine from DATABASE_URL
│   │   │   └── ops.py                 # shared read/insert/replace/ingested helpers
│   │   ├── scrape/
│   │   │   ├── scrape_reports.py      # downloads daily bulletin PDFs into data/raw/reports/
│   │   │   ├── scrape_boursenews.py   # boursenews.ma news articles
│   │   │   └── scrape_holidays.py     # market holiday calendar
│   │   ├── extract/
│   │   │   └── extract_reports.py     # parses bulletin PDFs into the bulletin_* tables
│   │   └── transform/
│   │       └── process_market.py      # ProcessMarket — normalized OHLCV -> market_daily/market_orders
│   ├── migrations/         # Alembic migrations (alembic.ini next to it)
│   ├── tests/              # mirrors app/, mocked HTTP, real Postgres — see "Database"
│   ├── Dockerfile          # image for the worker and the API (build context is the repo root)
│   └── pyproject.toml      # backend dependencies and project metadata, managed with uv
├── frontend/           # React + TypeScript + Vite app, see "Frontend"
├── web/                # old Reflex dashboard, stale, to be deleted at the end of the restructure
├── .github/workflows/  # CI: backend lint + tests on push/PR to main and restructure
├── .env                # local secrets/config, gitignored — see .env.example
├── .env.example        # template for .env, committed
├── docker-compose.yml  # Postgres, the worker, the API and the frontend
├── .dockerignore       # keeps .venv/data/tests/etc out of the Docker build context
├── CLAUDE.md           # guidance for Claude Code sessions working in this repo
└── README.md           # this file
```

All backend commands below run from `backend/` (`cd backend && uv sync`). `.env`, `data/` and
`logs/` stay at the repo root.

- `backend/app/constants.py` — official asset name/ISIN change history, the current listed-asset roster, MASI index and sector names, PDF section-title strings parsers match against (`TABLE_TITLES_DAILY`, keyed `PRICES`/`TRANSACTIONS`/`INDEX`), and the paths `ROOT_PATH` (repo root) and `RAW_PATH` (`data/raw/`). Each script under `scrape/`/`extract/`/`transform/` additionally defines its *own* URLs, file names and other literals at the top of the file.
- `backend/app/db/` — SQLAlchemy models, the engine, and `ops.py`'s small helpers every script uses to read and write tables (`read_frame`, `insert_frame`, `replace_frame`, `already_ingested`, `mark_ingested`). See "Database" below.
- `backend/app/scrape/` — `scrape_reports.py` saves bulletin PDFs as-is under `data/raw/reports/`; the news scraper and `scrape_holidays.py` parse pages inline and write straight to Postgres (no separate extract step).
- `backend/app/extract/` — parses those PDFs with `pdfplumber` into the `bulletin_*` tables, idempotently (tracks what it's already ingested in `ingested_reports`).
- `backend/app/transform/` — `ProcessMarket` reads the bulletin tables and `assets`, produces cleaned/joined DataFrames, and replaces `market_daily` and `market_orders` with the result.
- `backend/app/worker.py` — runs the scripts on a schedule. See "Worker" below.
- `backend/app/api/` and `backend/app/services/` — the read API the frontend calls. See "API" below.
- `frontend/` — the website. See "Frontend" below.

Full architecture notes (why each stage is shaped the way it is) live in `CLAUDE.md`.

---

## Setup

Copy `.env.example` to `.env` (gitignored) and fill in a real password, the same one in both
places:

```bash
cp .env.example .env
```

```bash
POSTGRES_USER=cse
POSTGRES_PASSWORD=<a long random password>
POSTGRES_DB=cse
DATABASE_URL=postgresql+psycopg://cse:<same password>@localhost:5432/cse
```

Then, from the repo root:

```bash
docker compose up -d --build
```

`--build` is needed the first time and after any code change, because the worker, the API and
the frontend run from locally built images. This starts four containers:

- **`db`** (container `cse-db`) — PostgreSQL, see "Database" below.
- **`worker`** (container `cse-worker`) — upgrades the database to the latest migration, then
  runs the pipeline on a schedule. See "Worker" below.
- **`api`** (container `cse-api`) — the FastAPI read API on **http://localhost:8000** (interactive
  docs at http://localhost:8000/docs). See "API" below.
- **`frontend`** (container `cse-frontend`) — the website on **http://localhost:3000**. See
  "Frontend" below.

### Local data directory

`data/` and `logs/` are **gitignored**. Typical layout:

```
data/
└── raw/
    └── reports/   # YYYY-MM-DD_daily_report.pdf, the immutable source of truth for prices
logs/
└── <script>/      # one log file per run, see "Logging"
```

`data/raw/reports/` is the only copy of the bulletins that can't be re-scraped cheaply (the
downloader only looks back about a month), so back it up. Everything in Postgres except the
`assets` table can be rebuilt from it and from the websites. The worker container bind-mounts
`./data/raw` and `./logs`, so files it writes show up in the same folders as when you run a script
on the host. It also uses public DNS servers (`1.1.1.1`, `8.8.8.8`), because
Docker Desktop on Windows/WSL can fail to resolve outside hostnames inside containers, which makes
every scrape fail with `NameResolutionError`.

---

## Database (PostgreSQL)

PostgreSQL holds every table the pipeline produces.

- **`db`** service in `docker-compose.yml` (`postgres:17`, container `cse-db`, port `5432`), data
  kept in the named Docker volume `pgdata` (a named volume rather than a bind mount, since Postgres'
  data directory permissions don't survive a Windows bind mount). `docker compose down` keeps it;
  `docker compose down -v` deletes it.
- `.env` needs `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` and `DATABASE_URL`.
  `DATABASE_URL` uses the `postgresql+psycopg://` driver prefix and `localhost`, for scripts run
  on the host; the worker container gets its own `DATABASE_URL` pointing at `db:5432`, built from
  the three `POSTGRES_*` values.
- `backend/app/db/models.py` holds the SQLAlchemy models, `backend/app/db/session.py` builds the
  engine from `DATABASE_URL`, `backend/app/db/ops.py` has the shared read/write helpers, and
  `backend/migrations/` holds the Alembic migrations.

| Table | Written by |
|---|---|
| `assets` | nothing yet: the symbol manifest that replaced the old `info.csv`, loaded once during the restructure |
| `bulletin_prices`, `bulletin_transactions`, `bulletin_index`, `ingested_reports` | `extract_reports.py` |
| `market_daily`, `market_orders`, `corporate_actions` | `process_market.py` (replaced every run) |
| `news_articles`, `ingested_articles` | `scrape_boursenews.py` |
| `holidays` | `scrape_holidays.py` |

The worker runs `alembic upgrade head` every time it starts. To do it by hand (e.g. before
running a script on the host):

```bash
cd backend
uv run alembic upgrade head
```

Tests that need Postgres are marked `postgres` and read `TEST_DATABASE_URL`; they are skipped when
it isn't set. CI runs them against a `postgres:17` service. To run them locally against the
compose database: `createdb` a separate `cse_test` database and set
`TEST_DATABASE_URL=postgresql+psycopg://cse:<password>@localhost:5432/cse_test` (they create and
drop every table).

---

## Worker

`backend/app/worker.py` replaces Dagster. It's a plain [APScheduler](https://apscheduler.readthedocs.io)
`BlockingScheduler` with two cron jobs in `Africa/Casablanca` time:

| Job | Cron | Runs |
|---|---|---|
| `daily` | `0 18 * * *` — 18:00 every day, skipped on weekends and holidays | `scrape_reports` → `extract_reports` → `process_market`, then `scrape_boursenews` |
| `monthly` | `0 0 1 * *` — midnight on the 1st | `scrape_holidays` |

The daily job first checks `is_trading_day(day, get_holiday_dates(engine))`: a weekday that isn't
in the `holidays` table. An empty `holidays` table (before `scrape_holidays.py` has ever run) just
means no weekday is skipped. If any of the three price steps fails, the rest of that chain is
skipped but the news scrape still runs; the error and its traceback land in the worker's log.

```bash
docker compose logs -f worker              # follow the worker's console output
uv run python -m app.worker                # or run the scheduler on the host instead of in Docker
uv run python -m app.worker daily          # run the daily job once, now, and exit
uv run python -m app.worker monthly        # same for the monthly job
```

Runs missed while the worker wasn't running (computer off, Docker stopped) aren't replayed, but
nothing is lost: the bulletin downloader looks back to the 20th of the previous month, extraction
picks up every PDF not yet in `ingested_reports`, and the news scraper walks the newest listing
pages, so the next run catches up.

---

## API

`backend/app/api/` is a [FastAPI](https://fastapi.tiangolo.com) app that only reads from Postgres.
Routes live in `api/routes/` (one module per area), return Pydantic models from `api/schemas.py`,
and get the database engine through the `get_db_engine` dependency in `api/deps.py`. The queries
and calculations themselves live in `backend/app/services/`, so they can be tested without HTTP.

| Route | Returns |
|---|---|
| `GET /api/health` | `{"status": "ok"}` |
| `GET /api/market/overview` | the latest bulletin date and, for MASI, total market capitalization and total daily volume, the latest value with its change from the previous trading day (404 before any data exists) |
| `GET /api/market/daily?start=&end=` | one row per trading day: MASI close, total market capitalization and total volume in MAD (dates optional, `YYYY-MM-DD`) |
| `GET /api/market/activity?start=&end=` | one row per trading day: how many stocks rose, fell or didn't move, the share that rose (%), the share that traded over 100,000 MAD (%), and turnover (traded value as a % of market capitalization) |
| `GET /api/market/concentration?start=&end=&top=` | one row per week: the share (%) of the week's traded value that went to the `top` (default 5) stocks with the largest market capitalization |
| `GET /api/assets` | every symbol in `market_daily` with its latest close, day change (%), market capitalization and traded value, largest first; `listed` is false for assets missing from the latest bulletin |
| `GET /api/assets/{symbol}` | name, sector, first and latest dates, share of total market capitalization (%), and the latest close, market capitalization and traded value with their change from the previous trading day |
| `GET /api/assets/{symbol}/daily?start=&end=` | one row per trading day: open, high, low, close, shares traded, traded value (MAD), number of transactions, market capitalization and share of the market (%) |
| `GET /api/assets/{symbol}/trades?day=` | the day's trades from `market_orders` (market, price, quantity, value, contracts); without `day`, the latest day that has any |
| `GET /api/assets/{symbol}/volume-profile?start=&end=&bins=` | traded value summed into `bins` (default 20) equal price bands between the lowest and highest traded price in the range |
| `GET /api/assets/{symbol}/correlations?start=&end=&top=` | the correlation of the asset's daily changes with every other stock's over the range (at least 20 common sessions), the `top` (default 10) highest and lowest |
| `GET /api/sectors/market-cap?sessions=` | for the last `sessions` (default 30) trading days, each sector's share (%) of the market capitalization of stocks with a sector; rows ordered by the latest market capitalization |
| `GET /api/sectors/traded-value?sessions=` | the same grid for each sector's share (%) of the session's traded value |
| `GET /api/sectors/returns?sessions=&period=&weighting=` | the same grid for each sector's return (%): `period` is `1d`, `5d`, `mtd` (from the last close of the previous month) or `ytd` (from the last close of the previous year), and `weighting` is `equal` (the average of its stocks) or `market_cap` |
| `GET /api/indices` | every index in `bulletin_index` (broad first, then sectors, in `constants.py` order) with its latest close and its change over the last day, 1 month, year to date and 1 year (%) |
| `GET /api/indices/history?names=&names=&start=&end=` | the daily closes of 1 to 10 indices, one list per name |
| `GET /api/indices/performance?start=&end=` | every index's change (%) over the range, from the last close on or before `start` (or the first close in the range) to the last close in it |
| `GET /api/news?q=&category=&tag=&limit=&offset=` | `news_articles`, newest first, as `{total, items}`: each with an `id`, title, publication date, the date as scraped, category, author, lead, image and tags. `q` matches every word in the title, lead or text, ignoring case and accents; `limit` is 1 to 100 (default 20) |
| `GET /api/news/filters` | every category and the 30 most used tags, with their article counts |
| `GET /api/news/{id}` | one article with its text split into paragraphs (404 for an unknown `id`) |

Every `/api/assets/{symbol}...` route returns 404 for a symbol that isn't in `market_daily`.

A news article's `id` is the MD5 of its URL. `news_articles` stores dates as the text scraped from
the page, so `services/news.py` reads them (`12 janvier 2025`, `1er février 2024 à 10h30`,
`12/01/2025`, ...) to sort newest first, falling back to the listing page's date; an article whose
date can't be read comes last, with `published` null and the raw text in `date_text`.

To run it on the host instead of in Docker, from `backend/`:

```bash
uv run uvicorn app.api.main:app --reload    # http://localhost:8000, docs at /docs
```

API tests (`backend/tests/api/`) use FastAPI's `TestClient` with `get_db_engine` overridden to
the test database.

---

## Frontend

`frontend/` is a [React](https://react.dev) + TypeScript app built with [Vite](https://vite.dev),
with charts drawn by [Recharts](https://recharts.org). It talks to the backend only through
`/api/...`: in Docker, nginx serves the built app and forwards `/api/` to the `api` container; in
development, Vite's dev server forwards it to `http://localhost:8000` (override with `API_URL`).

```bash
cd frontend
npm install
npm run dev       # http://localhost:5173, needs the API running (in Docker or on the host)
npm run lint      # oxlint
npm test          # vitest
npm run build     # type-check and build into dist/
```

Layout:

- `src/api.ts` — typed fetch helpers, one per API route.
- `src/App.tsx` — the header and the routes (`react-router`): `/` overview, `/assets` asset list,
  `/assets/:symbol` asset detail, `/sectors` sectors, `/indices` indices, `/indices/:name` one index, `/news` news,
  `/news/:id` one article.
- `src/pages/` — one component per page.
  - `Overview.tsx` has the stat tiles (MASI, market capitalization, daily volume, each with its
    change from the previous trading day), the latest session (stocks up, down and unchanged, and
    the top 5 gainers, losers and most traded), a market map of the listed stocks sized by market
    capitalization and colored by their day change, one row of filters (range 1M/3M/6M/1Y/YTD/All
    and moving-average window 5–100 days) and three charts: MASI, market capitalization and daily
    volume, the last two with the daily value and its moving average. Under "Market activity":
    the share of stocks that rose, the share that traded over 100,000 MAD, turnover (each with
    its moving average) and the weekly share of traded value in the 5 largest stocks.
  - `Assets.tsx` is a sortable table of every asset (symbol, name, sector, close, day change,
    market cap, traded value) with a search box and a Listed/All switch; a row opens its page.
  - `AssetDetail.tsx` has the asset's stat tiles (close, market cap, traded value), the same
    filters and the close price chart. "Returns and risk": the return since the start of the
    range next to MASI's, drawdown from the highest close so far, and volatility (annualized) and
    Sharpe ratio (2.5% risk-free rate) over the window chosen in the filters. "Trading": traded
    value, turnover and share of total market cap, then traded value by price band. "Correlation":
    the 10 most and least correlated stocks over the range, each bar opening that stock. Last, the
    trades of one day (latest by default, with previous/next and a date picker).
  - `Sectors.tsx` has a sessions filter (20/30/60/120) and three heatmaps, one row per sector and
    one column per session, sorted by the latest market capitalization: share of market
    capitalization, share of traded value, and returns (1D, 5D, MTD or YTD, equal or market-cap
    weighted, on a red–gray–blue scale centered on zero).
  - `Indices.tsx` has a range filter, a chart comparing up to five indices rebased to 100 at the
    start of the range (MASI, MASI 20 and Mid and Small Cap by default), the sector indices ranked
    by their change over the range with MASI's change as a dashed line, and a sortable table of
    every index (close, day, 1 month, YTD, 1 year) that can show all, broad or sector indices.
  - `IndexDetail.tsx` has the index's close, its 1 month, YTD and 1 year returns and its close
    chart with the range filter.
  - `News.tsx` lists the articles 20 per page, newest first, with a search box, category and tag
    filters, all kept in the address bar so back and forward work; clicking a tag filters by it.
  - `NewsArticle.tsx` shows one article (date, category, author, lead, image, text, tags) with a
    link to the original; its back link returns to the list with the same filters.
- `src/components/` — `StatCard`, `ChipGroup` (the filter buttons), `PctChange` (arrow and
  percentage), `TimeSeriesChart` (legend, hover tooltip, and a "Show table" view of the plotted
  values, or several series with a baseline and extra controls), `VolumeProfileChart`
  (horizontal bars, the band holding the latest close highlighted), `RankedBarChart` (ranked
  bars around zero, with a table view), `PerformanceChart` (the sector index ranking built on it),
  `Heatmap` (a grid with a hover readout, a color scale and a table view), `MarketMap` (the
  overview's treemap), `MoversPanel` (the latest session), `SortHeader` (sortable table headers),
  `TradesPanel`, `TagList` (news tags) and `NewsImage` (an article image that hides itself if it
  fails to load).
- `src/series.ts` — range cut-off, moving average and chart series, computed in the browser from
  the daily rows, so changing a filter doesn't refetch them (only the price-band chart refetches,
  since it's summed in SQL), plus rebasing indices to 100. `src/table.ts` sorts tables,
  `src/assetList.ts` filters the asset list, `src/indices.ts` holds the short sector index
  names and the compared-index color slots, `src/news.ts` reads and writes the news filters
  in the address bar, `src/analytics.ts` computes the asset page's returns, drawdown, volatility,
  Sharpe ratio and ratios from the daily rows, `src/sectors.ts` holds the sector page's options
  and color scale limits, and `src/colors.ts` mixes the heatmap and market map colors (in OKLab)
  and picks readable label colors.
- `src/format.ts` — dates, MAD amounts, percentages and axis ticks.
- `src/theme.ts` and `src/styles.css` — colors and layout. The chart colors were checked for
  contrast and color-blind separation against the dark panel.

---

## Logging

Logging is a decorator, not code inside the scripts. Pipeline modules contain only their own
logic: no `import logging`, no `logger.info(...)` calls, no setup call in `main()`. Instead, the
functions worth tracing are decorated with `@logged` from `backend/app/log.py` (built on
[loguru](https://github.com/Delgan/loguru)):

```python
from app.log import logged


@logged
def main() -> None:
    ...


@logged(level="DEBUG")
def fetch_page(session, url: str) -> str:
    ...


@logged(suppress=True)
def download_file(url: str, path: Path, session) -> bool:
    ...
```

Each call logs a `start name(args)` line and a `done name(args) in 1.23s -> result` line. Simple
arguments and results (strings, numbers, dates, paths) are shown as values; collections are shown
as `type[len]` (e.g. `list[12]`, `DataFrame[3400]`) and other objects by type name. An exception is
logged once with its full traceback, then re-raised, or swallowed with `None` returned when the
decorator has `suppress=True`, which is how per-item loops (one PDF, one bulletin date) carry on
past a single failure. So when a function needs to report something, make it a return value and
let the decorator log it, rather than adding a log call.

`backend/app/log.py` configures two sinks when first imported:

| Sink | Level | Destination |
|---|---|---|
| Console | `INFO`, or the `LOG_LEVEL` env var if set | stderr |
| File | `DEBUG` always | `logs/<entry_script>/log_<yyyy-mm-dd_HH-mm>.log`, one file per run, the 10 newest kept |

`logs/` is gitignored, the same as `data/`. To see `DEBUG`-level calls on the console too:

```bash
LOG_LEVEL=DEBUG uv run python -m app.scrape.scrape_reports
```

---

## Usage

Each script can also be run by hand from `backend/`, with `db` up (`docker compose up -d db`) and
`.env` filled in.

### 1. Download official PDFs (`backend/app/scrape/scrape_reports.py`)

Attempts weekdays from the **20th of the previous month** through today (skips weekends).

```bash
uv run python -m app.scrape.scrape_reports
```

PDFs are saved to `data/raw/reports/YYYY-MM-DD_daily_report.pdf`, written to a `.tmp` file first
and renamed into place, so an interrupted download never leaves a half-written PDF. Dates already
in the folder are skipped.

### 2. Extract structured data from PDFs (`backend/app/extract/extract_reports.py`)

```bash
uv run python -m app.extract.extract_reports
```

1. Lists every PDF under `data/raw/reports/`, and skips any already recorded in
   `ingested_reports` (keyed by the path relative to `data/raw/`, e.g.
   `reports/2025-01-15_daily_report.pdf`).
2. For each new PDF: inserts rows into `bulletin_prices`, `bulletin_transactions` and
   `bulletin_index`, and records the PDF in `ingested_reports`, all in one transaction. A PDF that
   fails to parse leaves no rows behind and is retried on the next run.

Every stock row in the prices table is kept, listed or not. Its name comes from `ASSETS` or
`REMOVED_ASSETS` in `backend/app/constants.py` when its ISIN is there, otherwise from the bulletin
itself (or the ISIN when the bulletin gives none). Rows whose name starts with `2L`
(`NON_STOCK_PREFIXES`) aren't stocks and are skipped. Transactions are kept for those names and
for the names in that day's prices. Index names are mapped to today's: the sector indices used to
be printed without the `MASI ` prefix (`ASSURANCES` is now `MASI ASSURANCES`) and with `&` where
they now say `ET`, and `INDEX_NAME_CHANGE` covers other renames (`MSI 20` is now `MASI 20`).
Unprefixed sector names are ignored in a bulletin that already prints the prefixed ones.

When a new stock is listed (or one is renamed) after its first bulletins were extracted, add it to
`constants.py` and to the `assets` table, then extract those bulletins again and rebuild the
market tables:

```bash
uv run python -m app.extract.extract_reports --redo-from 2026-11-16   # deletes rows from that date on, re-extracts
uv run python -m app.extract.extract_reports --redo-all               # deletes every row, re-extracts every PDF
uv run python -m app.transform.process_market
```

### 3. News scraping (`backend/app/scrape/scrape_boursenews.py`)

```bash
uv run python -m app.scrape.scrape_boursenews
```

Scrapes boursenews.ma's "marchés" article listing pages. Each run:

1. Reads every URL already in `news_articles`.
2. Walks listing pages (bounded by `START_PAGE`/`END_PAGE`/`MAX_NEW_ARTICLES` at the bottom of
   the script, or all pages if `SCRAPE_ALL` is set), collecting article URLs not already stored.
3. Fetches the full text for each new URL and inserts one row per article into
   `news_articles` (`url` is the primary key — a URL that somehow fetches twice in the same run
   is deduplicated with `ON CONFLICT ... DO NOTHING`). A failed fetch is still inserted, with
   `error` set and the article-body fields left `NULL`, so it doesn't silently disappear. Every
   fetched URL (successful or not) is also recorded in `ingested_articles` via the same
   `mark_ingested` helper the extractor uses.

### 4. Market normalization (`backend/app/transform/process_market.py`)

```bash
uv run python -m app.transform.process_market
```

`ProcessMarket()` loads `assets`, `bulletin_prices`, `bulletin_transactions` and
`bulletin_index` from Postgres, and `get_market()` joins prices with transactions, detects and backdates bonus-share events, normalizes prices for
par-value splits, bonus shares and the merger exchange ratios listed in `SHARE_EXCHANGES`
(`constants.py`), and computes market-cap/turnover/dominance/spread metrics.
`save_market()` then replaces the contents of `market_daily` with the result rather than
appending, since the full history is recomputed from the bulletin tables on every run, not
incrementally extended.

`get_orders(df_market)` takes that `market_daily` result and produces `market_orders` — the same
individual-transaction rows as `bulletin_transactions` (`asset`, `price`,
`quantity`, `quantity_mad`, `number_of_contracts`, `market`, `date`), but with `price` and
`quantity` normalized by the same per-`(asset, date)` ratio `market_daily`'s `close` was adjusted
by (derived from `close` / raw close, so it's automatically consistent with whatever split/bonus
adjustment `get_market()` actually applied — both split and bonus events adjust `quantity`,
inversely to `price`). `quantity_mad` is left as originally recorded, since it's the actual MAD
value exchanged at the time and `price x quantity` is invariant under the adjustment.
`save_orders()` replaces `market_orders` the same way.

`get_corporate_actions(df_market)` lists every event the normalization found, one row each, into
`corporate_actions`: splits, bonus share issues, share exchanges, capital increases and reductions,
smaller share-count or par-value changes and unclassified ones, each stock's first and last
appearance in the bulletins (`listing`, `delisting`), and the renames and ISIN changes recorded with
their dates in `constants.py` (`name_change`, `isin_change`). `asset` and `symbol` are the name and
ticker at the time of the event (LABEL VIE, LBV before 2026-12-15), `current_asset` and
`current_symbol` today's. Each row has the shares outstanding, par value
and close before and after, the new shares per old share (`share_ratio`), the factor applied to
earlier prices in `market_daily` and `market_orders` (`price_factor`), whether the share count went
back within 5 sessions (`reverted`, likely a bulletin typo), and a plain-English `description`
that reads on its own. `save_corporate_actions()` replaces the table. Run this daily, after
`extract_reports.py`, so the tables reflect the latest bulletin.

### 5. Market holidays (`backend/app/scrape/scrape_holidays.py`)

```bash
uv run python -m app.scrape.scrape_holidays
```

Scrapes `market-data/jours-feries`, which embeds the exchange's holiday calendar as JSON in the
page's `drupalSettings` script tag (a plain GET, no browser).

1. Parses `drupalSettings.boursenova.holidays` into rows of `holidays` (`date`, `label` — French,
   `nature` — `"Fixe"` or `"Lunaire"`, `is_confirmed`, plus `scraped_at` for bookkeeping).
2. The page only ever returns the **current** year's calendar — there's no year query param
   support — and lunar-holiday dates start `is_confirmed = false`, getting confirmed later in the
   year. So each run deletes that year's existing rows and re-inserts the fresh batch (a
   per-year replace), preserving any prior years' rows already collected by earlier runs.

Runs monthly from the worker. The daily job depends on this table to know which dates to skip,
so a fresh install with no `holidays` rows yet just means it never skips a weekday until this
script has run once.

---

## Web dashboard (old)

`web/` is the old [Reflex](https://reflex.dev) dashboard. It reads DuckDB snapshots that the
pipeline stopped producing during the restructure, so its data no longer updates, and its sync
script was removed along with object storage. All of its pages and charts have been ported to
`frontend/` and `backend/app/services/`, except the MASI candlestick (the bulletins only give
the index's close), the ticker tape and the sector badges; it stays until the final cleanup,
and will then be deleted. It has its own `requirements.txt` and virtual environment: don't install its
dependencies into `backend/.venv`.

### App structure

- `web/app/app.py` — the `rx.App` instance and page functions. Currently one page, `index()` at
  `/`: MASI/market-cap/daily-volume stat cards plus the MASI candlestick, market-cap evolution,
  and daily-volume charts.
- `web/app/analytics/` — plain-pandas functions (no Reflex/Plotly import) that take a warehouse
  DataFrame and return chart- or stat-ready data: `overview.py` (breadth, top movers, dominance,
  market-cap/volume snapshots), `market.py` (volume/market-cap/breadth/turnover/concentration
  time series, sector weight/rotation/returns pivots), `asset.py` (per-asset correlation), and
  `indices.py` (broad-market-index snapshots and OHLC series). Kept free of any UI dependency so
  they're independently testable and reusable from a notebook.
- `web/app/components/` — the Reflex+Plotly layer: `chart_theme.py`'s `themed()` applies the
  shared dark theme (ink background, brass/jade/rust accents) to every `go.Figure`;
  `market_charts.py`, `asset_charts.py`, `overview_charts.py` build the actual chart components;
  `stat_card.py`, `ticker.py`, `sector_pill.py` are smaller UI primitives.
- `web/app/styles.py` — the color/font tokens (`INK`, `IVORY`, `BRASS`, `JADE`, `RUST`, etc.)
  shared by both `components/chart_theme.py` and the page layout in `app.py`.

Not every analytics/component module is wired into a page yet — `asset.py`, `indices.py`,
`asset_charts.py`, `overview_charts.py`, `ticker.py`, and `sector_pill.py` exist but only
`overview.py` and `market_charts.py` are currently used, from `app.py`'s single overview page.

`rxconfig.py` enables Reflex's `SitemapPlugin`, `TailwindV4Plugin`, and `RadixThemesPlugin` (dark
appearance, no background — the app supplies its own via `styles.py`). Reflex's own build output
(`web/.web/`, `web/.states/`, `web/*.db`, `web/reflex.lock/`) is gitignored/dockerignored, the same
pattern as the root project's `data/`/`logs/`.

---

## Design notes

- **French PDF quirks**: Section titles are matched in normalized form (including duplicated-letter artifacts that sometimes appear in extracted text), so parsers stay robust across bulletin versions.
- **TLS**: The CSE downloader may use `verify=False` for HTTPS in line with common scraping setups; tighten this if you pin certificates in your environment.
