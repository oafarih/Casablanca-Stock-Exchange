# Casablanca Stock Exchange — data toolkit

Python utilities to collect and normalize market data for **Bourse de Casablanca** (Casablanca Stock Exchange): official daily PDF bulletins from the exchange's media site, extracted into PostgreSQL along with scraped boursenews.ma news articles and a derived, normalized market table.

> **Restructure in progress.** The project is moving to a frontend → backend → database design (React frontend, FastAPI backend with an ingestion worker, PostgreSQL). Step 1 moved the pipeline into `backend/` and dropped the TradingView (OHLCV and fundamentals), live-market and Le Boursier sources. Step 2 added PostgreSQL with a one-time import from the old DuckDB warehouses (see "Database"). Step 3 moved every pipeline script to read and write PostgreSQL. Raw bulletin PDFs still live in object storage and Dagster still runs the schedules until the later steps replace them.

---

## What this project does

| Stage | Role |
|--------|------|
| **Download PDFs** | Fetches official French daily bulletins (`BCFR_YYYYMMDD`) from [Casablanca Bourse media](https://media.casablanca-bourse.com/), uploaded straight to object storage. |
| **Extract tables** | Parses those PDFs with `pdfplumber` and loads structured rows into Postgres (`bulletin_prices`, `bulletin_transactions`, `bulletin_index`). |
| **News scraping** | Scrapes boursenews.ma market articles into `news_articles`, deduplicated by URL. |
| **Market holidays** | Scrapes the exchange's current-year holiday calendar (fixed and lunar dates, confirmation status) into `holidays`, driving which dates the daily schedule skips — runs monthly. |
| **Market normalization** | Rebuilds a clean, split/bonus-share-adjusted OHLCV table (with market-cap and dominance metrics) and normalized transactions from the extracted bulletins into `market_daily` and `market_orders`. |

The codebase encodes the exchange's naming conventions (listed companies, MASI family indices, sectors, segments) in `backend/app/constants.py` so parsers can validate and align rows with official terminology.

---

## Project layout

```
.
├── backend/
│   ├── app/
│   │   ├── constants.py            # domain data shared across every stage — see below
│   │   ├── log.py                  # @logged decorator (loguru), see "Logging"
│   │   ├── db/
│   │   │   ├── models.py              # SQLAlchemy models, see "Database"
│   │   │   ├── session.py             # engine from DATABASE_URL
│   │   │   ├── ops.py                 # shared read/insert/replace/ingested helpers
│   │   │   └── import_duckdb.py       # one-time DuckDB -> Postgres import
│   │   ├── scrape/
│   │   │   ├── scrape_reports.py      # downloads daily bulletin PDFs
│   │   │   ├── scrape_boursenews.py   # boursenews.ma news articles
│   │   │   └── scrape_holidays.py     # market holiday calendar (monthly_schedule)
│   │   ├── extract/
│   │   │   └── extract_reports.py     # parses bulletin PDFs into the bulletin_* tables
│   │   ├── storage/
│   │   │   ├── client.py              # boto3 S3 client from .env
│   │   │   └── warehouse.py           # DuckDB download/upload, used only by import_duckdb
│   │   ├── transform/
│   │   │   └── process_market.py      # ProcessMarket — normalized OHLCV -> market_daily/market_orders
│   │   └── orchestration/
│   │       ├── assets.py       # one Dagster @asset per script, each calling that script's main()
│   │       └── definitions.py  # daily_pipeline / monthly_pipeline jobs + schedules
│   ├── migrations/         # Alembic migrations (alembic.ini next to it)
│   ├── tests/              # mirrors app/, mocked S3/HTTP, real Postgres — see "Database"
│   ├── Dockerfile          # image for dagster-webserver/dagster-daemon (build context is the repo root)
│   └── pyproject.toml      # backend dependencies and project metadata, managed with uv
├── web/                # Reflex dashboard app, separate from backend/ — see "Web dashboard" below
│   ├── app/               # Reflex app package (pages, analytics, components, styles)
│   ├── sync/
│   │   └── sync_warehouses.py  # pulls old DuckDB snapshots from object storage into web/data/
│   ├── assets/             # static assets (favicon, app.css)
│   ├── rxconfig.py         # Reflex app config
│   └── requirements.txt    # its own dependencies — separate venv from the backend's
├── .github/workflows/  # CI: backend lint + tests on push/PR to main
├── .env                # local secrets/config, gitignored — see .env.example
├── .env.example        # template for .env, committed
├── docker-compose.yml  # Postgres + object storage + Dagster, see "Database" / "Storage backend" / "Orchestration"
├── .dockerignore        # keeps .venv/data/tests/etc out of the Docker build context
├── CLAUDE.md           # guidance for Claude Code sessions working in this repo
└── README.md           # this file
```

All backend commands below run from `backend/` (`cd backend && uv sync`). `.env`, `data/` and
`logs/` stay at the repo root.

- `backend/app/constants.py` — bucket names, official asset name/ISIN change history, the current listed-asset roster, MASI index and sector names, PDF section-title strings parsers match against (`TABLE_TITLES_DAILY`, keyed `PRICES`/`TRANSACTIONS`/`INDEX`), and `SYMBOLS_INDUSTRY` (symbol → `Banking`/`Insurance`/`Real_Estate`/`Other`), kept for the upcoming PDF-based fundamentals. Each script under `scrape/`/`extract/`/`transform/` additionally defines its *own* bucket-key and other per-script constants at the top of the file.
- `backend/app/log.py` — the `@logged` decorator every traced function uses instead of in-code logging. See "Logging" below.
- `backend/app/db/` — SQLAlchemy models, the engine, and `ops.py`'s small helpers every script uses to read and write tables (`read_frame`, `insert_frame`, `replace_frame`, `already_ingested`, `mark_ingested`). See "Database" below.
- `backend/app/scrape/` — `scrape_reports.py` uploads bulletin PDFs as-is to `cse-scraped`; the news scraper and `scrape_holidays.py` parse pages inline and write straight to Postgres (no separate extract step).
- `backend/app/extract/` — parses raw bulletin PDFs with `pdfplumber` into the `bulletin_*` tables, idempotently (tracks what it's already ingested in `ingested_reports`).
- `backend/app/storage/` — the S3 client (`client.py`) used to read and write the raw PDFs, and the DuckDB download/upload helpers (`warehouse.py`) that only the one-time import still uses.
- `backend/app/transform/` — `ProcessMarket` reads the bulletin tables and `assets`, produces cleaned/joined DataFrames, and replaces `market_daily` and `market_orders` with the result.
- `backend/app/orchestration/` — Dagster wiring; doesn't do any work itself, just calls each script's `main()` on a schedule. See "Orchestration" below.

Full architecture notes (why each stage is shaped the way it is) live in `CLAUDE.md`.

---

## Local data directory

The `data/` directory is **gitignored**; `docker compose up -d` creates `buckets/` and
`dagster_home/` on its own. Typical layout:

```
data/
├── buckets/       # buckets container's on-disk data, see "Storage backend" below
├── dagster_home/  # Dagster's own state (schedules, run history), see "Orchestration" below
└── warehouse/     # old DuckDB files, only written by the one-time import, see "Database"
```

The Postgres data itself lives in the `pgdata` Docker volume, not under `data/`.
`ROOT_PATH` in `backend/app/constants.py` is the repo root (two levels above that file).

---

## Storage backend

Raw bulletin PDFs are stored in S3-compatible object storage rather than plain local files
(a later restructure step moves them to a local folder), so they get versioning/integrity checks and are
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
docker compose up -d --build
```

`--build` is needed the first time (and after any code change) because two of the four services
build a local image; `docker compose up -d` alone is fine once that image exists and nothing's
changed. This starts five containers:

- **`buckets`** (container `cse-buckets`) — the object store itself. S3 API on
  `http://localhost:9000`, admin console on `http://localhost:9001` (log in with the
  credentials from `.env`).
- **`buckets-init`** (container `cse-buckets-init`) — a one-shot job that waits for `buckets`
  to be healthy, then creates the buckets below (each with versioning enabled) and exits.
  Safe to re-run — existing buckets are skipped, not recreated.
- **`db`** — PostgreSQL, see "Database" below.
- **`dagster-webserver`** / **`dagster-daemon`** — orchestrate the pipeline scripts on a
  schedule; both wait for `db` to be healthy and `buckets-init` to finish. See "Orchestration" below.

| Bucket | Holds |
|---|---|
| `cse-scraped` | Raw daily bulletin PDFs under `reports/` (immutable source of truth, still read and written by the pipeline). Also the old `news/boursenews.duckdb` and `holidays/holidays.duckdb`, no longer written. |
| `cse-extracted` | The old `reports.duckdb`, no longer written. |
| `cse-ready` | The old `info.csv`, `market.duckdb` and `ohlcv.duckdb`, no longer written; only the one-time import and the old `web/` dashboard read them. |

All are versioned for the same reason: an accidental overwrite or a bad pipeline run is
recoverable, not destructive. To add or rename a bucket later, edit the `for b in ...` list in
the `buckets-init` service's `entrypoint` in `docker-compose.yml`.

### Persistence

Data is bind-mounted to `./data/buckets` on disk (not an anonymous Docker volume), so:

- Stopping Docker, closing your laptop, or restarting later — your files are untouched.
- `docker compose down` (without `-v`) — same; the bind-mounted folder isn't part of what
  gets torn down.
- The only ways to lose data are deleting `./data/buckets` yourself, or running
  `docker compose down -v` (there's no named volume here to remove, but as a habit: don't).

Because it's a real folder on disk rather than a Docker-managed volume, it's straightforward
to back up (`rsync`, Time Machine, etc.) independently of Docker.

### Notes

- `backend/app/storage/client.py`'s `get_client()` builds a boto3 `s3` client from `BUCKETS_ENDPOINT`,
  `BUCKETS_ROOT_USER`, and `BUCKETS_ROOT_PASSWORD` in `.env` — **all three are required, there's
  no default endpoint** (unlike the setup's first version, which defaulted to
  `http://localhost:9000`). Any script that needs to read or write a bucket should import
  `get_client()` from there rather than building its own client.
- Container env vars are `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` for both services in
  `docker-compose.yml` — Silo kept MinIO's env var names and S3 protocol unchanged, only the
  image/binary name changed, so `buckets` requires those names internally; `buckets-init` isn't
  required to use them (it's a plain shell entrypoint calling `mc`), but is set up to match for
  consistency. Both map from `BUCKETS_ROOT_USER`/`BUCKETS_ROOT_PASSWORD` in `.env`, which stays
  the one name you actually set, regardless of what runs underneath.
- `docker-compose.yml` pins `pgsty/silo` (not the older `pgsty/minio` image name) since that's
  the name receiving primary updates going forward.

---

## Database (PostgreSQL)

PostgreSQL holds every table the pipeline produces. Restructure step 2 added it and filled it
with a one-time import from the old DuckDB warehouses; since step 3 every pipeline script reads
and writes it directly, and the DuckDB files are no longer updated.

- **`db`** service in `docker-compose.yml` (`postgres:17`, container `cse-db`, port `5432`), data
  kept in the named Docker volume `pgdata` (a named volume rather than a bind mount, since Postgres'
  data directory permissions don't survive a Windows bind mount). `docker compose down` keeps it;
  `docker compose down -v` deletes it.
- `.env` needs `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` and `DATABASE_URL` (see
  `.env.example`). `DATABASE_URL` uses the `postgresql+psycopg://` driver prefix.
- `backend/app/db/models.py` holds the SQLAlchemy models, `backend/app/db/session.py` builds the
  engine from `DATABASE_URL`, `backend/app/db/ops.py` has the shared read/write helpers, and
  `backend/migrations/` holds the Alembic migrations.

| Table | Written by | Imported once from |
|---|---|---|
| `assets` | the import only (the symbol manifest that replaced `info.csv`) | `cse-ready/info.csv` |
| `bulletin_prices`, `bulletin_transactions`, `bulletin_index`, `ingested_reports` | `extract_reports.py` | `reports.duckdb` |
| `market_daily`, `market_orders` | `process_market.py` (replaced every run) | `market.duckdb` |
| `news_articles`, `ingested_articles` | `scrape_boursenews.py` | `news/boursenews.duckdb` |
| `holidays` | `scrape_holidays.py` | `holidays/holidays.duckdb` |

First-time setup, from the repo root then `backend/`:

```bash
docker compose up -d db
cd backend
uv run alembic upgrade head              # create the tables
uv run python -m app.db.import_duckdb    # copy every DuckDB warehouse and info.csv into Postgres
```

The import empties each target table and re-inserts it from the DuckDB files, so **don't run it
again** once the pipeline has written new rows to Postgres: it would replace them with the older
DuckDB data. It reads the local `data/warehouse/` cache, downloading a warehouse from its bucket
only if no local copy exists.

Tests that need Postgres are marked `postgres` and read `TEST_DATABASE_URL`; they are skipped when
it isn't set. CI runs them against a `postgres:17` service. To run them locally against the
compose database: `createdb` a separate `cse_test` database and set
`TEST_DATABASE_URL=postgresql+psycopg://cse:<password>@localhost:5432/cse_test` (they create and
drop every table).

---

## Orchestration

The pipeline scripts under "Usage" below can be run by hand, but `docker compose up -d --build`
also brings up [Dagster](https://dagster.io) to run them on a schedule, in Docker so the same
setup works on macOS, Windows, and eventually a cloud server. Dagster UI:
**http://localhost:3000** — the Deployment tab shows both schedules as `RUNNING`, and you can
trigger any job manually from there.

### What's scheduled

Three jobs, all in `Africa/Casablanca` time, defined in `backend/app/orchestration/definitions.py`:

| Job | Schedule | Cron | Assets |
|---|---|---|---|
| `daily_pipeline` | `daily_schedule` | `0 18 * * *` — daily at 18:00, skipped on weekends/holidays | `scrape_reports`, `scrape_boursenews`, `extract_reports`, `process_market` |
| `monthly_pipeline` | `monthly_schedule` | `0 0 1 * *` — midnight on the 1st | `scrape_holidays` |

`backend/app/orchestration/assets.py` has one `@asset` per script; each asset's body is just a call to
that script's existing `main()` — no logic lives in the orchestration layer itself. The real
dependency graph is encoded via each asset's `deps=`, not just execution order, so Dagster's
lineage view reflects how the data actually flows:

- `extract_reports` depends on `scrape_reports` (needs the PDFs it uploads).
- `process_market` depends on `extract_reports` (needs the `bulletin_*` tables).

`scrape_boursenews` has no dependencies, so Dagster runs it in parallel with the bulletin chain
within `daily_pipeline`. `scrape_holidays` rides its own monthly
cadence, since the exchange only ever publishes one holiday calendar per year.

### Skipping weekends and holidays

`daily_schedule` can't rely on cron alone to skip the exchange's holiday
dates — cron has no way to consult a database — so it passes `should_execute=` (a
`ScheduleDefinition` parameter Dagster evaluates on every tick, separate from the cron trigger
itself) pointing at `should_run_daily` in `backend/app/orchestration/schedule_utils.py`, built on:

- `is_trading_day(day, holiday_dates)` — `True` if `day` is a weekday (Mon–Fri) and not in
  `holiday_dates`.
- `get_holiday_dates(engine)` — reads every date out of the `holidays` table; an empty table
  (e.g. before `scrape_holidays.py` has ever run) gives an empty set, so no day is skipped.

`should_run_daily` checks `is_trading_day` against the tick's date, read from
`context.scheduled_execution_time` — the schedule's nominal tick time, not wall-clock
`datetime.now()` — so evaluation is deterministic regardless of when the daemon actually gets
around to it. `monthly_schedule` has no `should_execute`; it always runs on its cron tick.

### Containers

Both `dagster-webserver` and `dagster-daemon` build from `backend/Dockerfile`
(`python:3.12-slim`, `uv sync --no-dev`; no browser is needed any more since the Selenium-based
sources were removed), with the repo root as build context so `/app/data` lines up with `ROOT_PATH`. `dagster-webserver` only serves the UI and lets you
trigger runs by hand; `dagster-daemon` is what actually evaluates the two schedules and launches
runs — both need to be up for scheduled runs to happen.

Both containers:

- Depend on `db` being healthy and `buckets-init` completing successfully, so the database and
  buckets exist before any script tries to use them.
- Get `DATABASE_URL` pointing at `db:5432`, built from `POSTGRES_USER`/`POSTGRES_PASSWORD`/
  `POSTGRES_DB` in `.env` (`.env`'s own `DATABASE_URL` uses `localhost`, which only works on the host).
- Get `BUCKETS_ENDPOINT` overridden to `http://buckets:9000` in `docker-compose.yml` —
  `.env`'s `http://localhost:9000` only resolves for scripts run directly on the host, not from
  inside another container; `.env` itself is untouched, and `BUCKETS_ROOT_USER`/
  `BUCKETS_ROOT_PASSWORD` still come from there via the same `${...}` interpolation the `buckets`
  service uses.
- Share `DAGSTER_HOME=/opt/dagster/dagster_home`, bind-mounted to `./data/dagster_home` (same
  bind-mount pattern as `./data/buckets` for `buckets`), so schedule state and run history
  survive container restarts instead of resetting every time.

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
def download_file(url: str, key: str, session, client) -> bool:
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

### 1. Download official PDFs (`backend/app/scrape/scrape_reports.py`)

Attempts weekdays from the **first day of the current month** through today (skips weekends).

```bash
uv run python -m app.scrape.scrape_reports
```

Requires the buckets container running (`docker compose up -d`) and a valid `.env` — PDFs are
uploaded straight to `cse-scraped/reports/YYYY-MM-DD_daily_report.pdf`. Dates already in
the bucket are skipped.

### 2. Extract structured data from PDFs

**Daily bulletins** (`backend/app/extract/extract_reports.py`) — reads PDFs from
`cse-scraped/reports/` and loads rows into Postgres:

```bash
uv run python -m app.extract.extract_reports
```

What it does, in order:

1. Lists every PDF under `cse-scraped/reports/`, and skips any already recorded in
   `ingested_reports`.
2. For each new PDF: downloads its bytes from the bucket and inserts rows into
   `bulletin_prices`, `bulletin_transactions` and `bulletin_index`, and records the PDF in
   `ingested_reports`, all in one transaction. A PDF that fails to parse leaves no rows behind
   and is retried on the next run.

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
par-value splits and bonus shares, and computes market-cap/turnover/dominance/spread metrics.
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
`save_orders()` replaces `market_orders` the same way. Run this daily, after
`extract_reports.py`, so both tables reflect the latest bulletin.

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

Also runnable by hand, but on `monthly_schedule` via the `scrape_holidays` asset — see
"Orchestration" above. Also worth noting: `daily_schedule` depends on
this table (via `should_run_daily` in `schedule_utils.py`) to know which
dates to skip, so a fresh install with no `holidays` rows yet just means that schedule
never skips a weekday until this script has run once.

---

## Web dashboard

`web/` is a small [Reflex](https://reflex.dev) (Python full-stack, compiles to React) dashboard
that visualizes the old DuckDB warehouses. Since restructure step 3 the pipeline writes to
Postgres instead, so its data no longer updates; it will be replaced by the React frontend. It's a separate app from the backend — its own `requirements.txt` (`pandas`, `duckdb`, `plotly`, `reflex`) and its own virtual
environment. Don't install its dependencies into `backend/.venv`, and don't add them to
`backend/pyproject.toml`.

```bash
cd web
uv venv && uv pip install -r requirements.txt   # or python -m venv .venv + pip install, same effect
python -m sync.sync_warehouses                  # pulls the data it reads into web/data/, see below
reflex run                                      # dev server at http://localhost:3000
```

### How it gets data

The app never talks to object storage or a DuckDB warehouse live. `web/sync/sync_warehouses.py`
downloads read-only snapshots into `web/data/` (gitignored, same as the root `data/`) as plain
local files:

| Sync mode | Files pulled |
|---|---|
| `python -m sync.sync_warehouses` | `info.csv`, `market.duckdb`, `ohlcv.duckdb` from `cse-ready`; `holidays.duckdb` from `cse-scraped/holidays/`; plus `name_changes.csv`/`isin_changes.csv`, written from `backend/app/constants.py`'s `NAME_CHANGE`/`ISIN_CHANGE` rather than downloaded. |

Each file downloads to a `.tmp` sibling and is renamed into place, so a sync killed mid-download
never leaves a partial file behind. A bucket/key that doesn't exist yet is logged and skipped, not
an error, since it'll just be picked up on a later sync. `web/app/data.py` then opens the local
`.duckdb` files read-only and loads them into module-level pandas DataFrames (`FACT_MARKET`,
`FACT_INDEX`, `INFO`) once, at process import — so a running `reflex run` process needs a restart
(after a fresh sync) to pick up new data; there's no live query per page load.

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
