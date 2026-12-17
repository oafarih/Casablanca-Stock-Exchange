# Casablanca Stock Exchange — data toolkit

Python utilities to collect and normalize market data for **Bourse de Casablanca** (Casablanca Stock Exchange): official daily PDF bulletins from the exchange's media site, structured DuckDB extracts, scraped boursenews.ma news articles, and a derived market-normalization warehouse.

> **Restructure in progress.** The project is moving to a frontend → backend → database design (React frontend, FastAPI backend with an ingestion worker, PostgreSQL). Step 1 moved the pipeline into `backend/` and dropped the TradingView (OHLCV and fundamentals), live-market and Le Boursier sources. Step 2 added PostgreSQL with a one-time import (see "Database"). Until the later steps land, the pipeline below still runs on DuckDB files in object storage, orchestrated by Dagster.

---

## What this project does

| Stage | Role |
|--------|------|
| **Download PDFs** | Fetches official French daily bulletins (`BCFR_YYYYMMDD`) from [Casablanca Bourse media](https://media.casablanca-bourse.com/), uploaded straight to object storage. |
| **Extract tables** | Parses those PDFs with `pdfplumber` and loads structured rows into a DuckDB warehouse (prices, transactions, index closes). |
| **News scraping** | Scrapes boursenews.ma market articles and stores them, deduplicated by URL, in a DuckDB warehouse. |
| **Market holidays** | Scrapes the exchange's current-year holiday calendar (fixed and lunar dates, confirmation status) into a DuckDB warehouse, driving which dates the daily live schedules skip — runs monthly. |
| **Market normalization** | Rebuilds a clean, split/bonus-share-adjusted OHLCV table (with market-cap and dominance metrics) from the extracted daily bulletins into a `market.duckdb` warehouse. |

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
│   │   │   └── import_duckdb.py       # one-time DuckDB -> Postgres import
│   │   ├── scrape/
│   │   │   ├── scrape_reports.py      # downloads daily bulletin PDFs
│   │   │   ├── scrape_boursenews.py   # boursenews.ma news articles
│   │   │   └── scrape_holidays.py     # market holiday calendar (monthly_schedule)
│   │   ├── extract/
│   │   │   └── extract_reports.py     # parses bulletin PDFs into DuckDB fact tables
│   │   ├── storage/
│   │   │   ├── client.py              # boto3 S3 client from .env
│   │   │   └── warehouse.py           # pull_warehouse()/push_warehouse() sync layer
│   │   ├── transform/
│   │   │   └── process_market.py      # ProcessMarket — normalized OHLCV -> market.duckdb
│   │   └── orchestration/
│   │       ├── assets.py       # one Dagster @asset per script, each calling that script's main()
│   │       └── definitions.py  # daily_pipeline / monthly_pipeline jobs + schedules
│   ├── migrations/         # Alembic migrations (alembic.ini next to it)
│   ├── tests/              # mirrors app/, mocked S3/HTTP — see CLAUDE.md's "Setup & commands"
│   ├── Dockerfile          # image for dagster-webserver/dagster-daemon (build context is the repo root)
│   └── pyproject.toml      # backend dependencies and project metadata, managed with uv
├── web/                # Reflex dashboard app, separate from backend/ — see "Web dashboard" below
│   ├── app/               # Reflex app package (pages, analytics, components, styles)
│   ├── sync/
│   │   └── sync_warehouses.py  # pulls warehouse snapshots from object storage into web/data/
│   ├── assets/             # static assets (favicon, app.css)
│   ├── rxconfig.py         # Reflex app config
│   └── requirements.txt    # its own dependencies — separate venv from the backend's
├── .github/workflows/  # CI: backend lint + tests on push/PR to main
├── .env                # local secrets/config, gitignored — see .env.example
├── .env.example        # template for .env, committed
├── docker-compose.yml  # object storage + Dagster orchestration, see "Storage backend" / "Orchestration" below
├── .dockerignore        # keeps .venv/data/tests/etc out of the Docker build context
├── CLAUDE.md           # guidance for Claude Code sessions working in this repo
└── README.md           # this file
```

All backend commands below run from `backend/` (`cd backend && uv sync`). `.env`, `data/` and
`logs/` stay at the repo root.

- `backend/app/constants.py` — bucket names, official asset name/ISIN change history, the current listed-asset roster, MASI index and sector names, PDF section-title strings parsers match against (`TABLE_TITLES_DAILY`, keyed `PRICES`/`TRANSACTIONS`/`INDEX`), and `SYMBOLS_INDUSTRY` (symbol → `Banking`/`Insurance`/`Real_Estate`/`Other`), kept for the upcoming PDF-based fundamentals. Each script under `scrape/`/`extract/`/`transform/` additionally defines its *own* warehouse-name/table-name/bucket-key constants at the top of the file.
- `backend/app/log.py` — the `@logged` decorator every traced function uses instead of in-code logging. See "Logging" below.
- `backend/app/scrape/` — fetches raw source material and uploads it as-is to `cse-scraped`, except the news scraper and `scrape_holidays.py`, which parse pages inline and store the result directly as a DuckDB warehouse (no separate extract step).
- `backend/app/extract/` — parses raw bulletin PDFs with `pdfplumber` into typed DuckDB fact tables, idempotently (tracks what it's already ingested in an `_ingested_*` table via the shared helpers in `backend/app/storage/warehouse.py`).
- `backend/app/storage/` — the S3 client (`client.py`) and pull/push-warehouse sync layer (`warehouse.py`) every extract/scrape/transform script depends on.
- `backend/app/transform/` — `ProcessMarket` reads a warehouse read-only, produces cleaned/joined DataFrames, and writes its derived warehouse back to `cse-ready`.
- `backend/app/orchestration/` — Dagster wiring; doesn't do any work itself, just calls each script's `main()` on a schedule. See "Orchestration" below.

Full architecture notes (why each stage is shaped the way it is) live in `CLAUDE.md`.

---

## Local data directory

The `data/` directory is **gitignored**; create it locally (`docker compose up -d` creates
`buckets/`/`dagster_home/` on its own; `warehouse/` is created by whichever script runs first).
Typical layout after running the tools:

```
data/
├── warehouse/     # local DuckDB files, see below
├── buckets/       # buckets container's on-disk data, see "Storage backend" below
└── dagster_home/  # Dagster's own state (schedules, run history), see "Orchestration" below
```

- `data/warehouse/` — local DuckDB files, one per named warehouse, each synced to a bucket at
  the start/end of the script that owns it: `reports.duckdb` ↔
  `cse-extracted`, `market.duckdb` ↔ `cse-ready`,
  `boursenews.duckdb` / `holidays.duckdb` ↔
  `cse-scraped` (under `news/` and `holidays/` respectively). See
  `backend/app/storage/warehouse.py`.

Paths are defined in `backend/app/constants.py`: `ROOT_PATH` is the repo root (two levels above `backend/app/constants.py`); everything else
(`data/warehouse/...`) is built from it per-script rather than centralized in one constant.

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
docker compose up -d --build
```

`--build` is needed the first time (and after any code change) because two of the four services
build a local image; `docker compose up -d` alone is fine once that image exists and nothing's
changed. This starts four containers:

- **`buckets`** (container `cse-buckets`) — the object store itself. S3 API on
  `http://localhost:9000`, admin console on `http://localhost:9001` (log in with the
  credentials from `.env`).
- **`buckets-init`** (container `cse-buckets-init`) — a one-shot job that waits for `buckets`
  to be healthy, then creates the buckets below (each with versioning enabled) and exits.
  Safe to re-run — existing buckets are skipped, not recreated.
- **`dagster-webserver`** / **`dagster-daemon`** — orchestrate the pipeline scripts on a
  schedule; both wait for `buckets-init` to finish. See "Orchestration" below.

| Bucket | Holds |
|---|---|
| `cse-scraped` | Raw daily bulletin PDFs under `reports/` (immutable source of truth); `news/boursenews.duckdb` — scraped boursenews.ma articles; and `holidays/holidays.duckdb` (table `fact_holidays`) — the exchange's holiday calendar from `scrape_holidays.py`. |
| `cse-extracted` | `reports.duckdb` (tables `fact_prices`, `fact_transactions`, `fact_index`) — structured-but-unvalidated tables extracted from the daily PDFs. |
| `cse-ready` | `info.csv` — the symbol manifest `process_market.py` reads; an `ohlcv.duckdb` left by the removed TradingView scraper may still be here and is only read by the old `web/` dashboard; `market.duckdb` (tables `fact_market` and `fact_orders`) — normalized daily OHLCV/market-cap/dominance metrics and split/bonus-normalized individual transactions from `process_market.py`. |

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

Restructure step 2 adds the PostgreSQL database that will replace the DuckDB-on-buckets
warehouses. For now it sits alongside them: the pipeline scripts still read and write DuckDB, and
the database is filled by a one-time import. Later steps move each script to write to Postgres
directly.

- **`db`** service in `docker-compose.yml` (`postgres:17`, container `cse-db`, port `5432`), data
  kept in the named Docker volume `pgdata` (a named volume rather than a bind mount, since Postgres'
  data directory permissions don't survive a Windows bind mount). `docker compose down` keeps it;
  `docker compose down -v` deletes it.
- `.env` needs `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` and `DATABASE_URL` (see
  `.env.example`). `DATABASE_URL` uses the `postgresql+psycopg://` driver prefix.
- `backend/app/db/models.py` holds the SQLAlchemy models, `backend/app/db/session.py` builds the
  engine from `DATABASE_URL`, and `backend/migrations/` holds the Alembic migrations.

| Table | Comes from |
|---|---|
| `assets` | `cse-ready/info.csv` |
| `bulletin_prices`, `bulletin_transactions`, `bulletin_index`, `ingested_reports` | `reports.duckdb` (`fact_prices`, `fact_transactions`, `fact_index`, `_ingested_reports`) |
| `market_daily`, `market_orders` | `market.duckdb` (`fact_market`, `fact_orders`) |
| `news_articles`, `ingested_articles` | `news/boursenews.duckdb` (`articles`, `_ingested_articles`) |
| `holidays` | `holidays/holidays.duckdb` (`fact_holidays`) |

First-time setup, from the repo root then `backend/`:

```bash
docker compose up -d db
cd backend
uv run alembic upgrade head              # create the tables
uv run python -m app.db.import_duckdb    # copy every DuckDB warehouse and info.csv into Postgres
```

The import empties each target table and re-inserts it, so it is safe to run again whenever you
want Postgres to catch up with the warehouses. It reads the same local `data/warehouse/` cache the
scripts use, downloading a warehouse from its bucket only if no local copy exists.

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
- `process_market` depends on `extract_reports` (needs `reports.duckdb`).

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
- `get_holiday_dates(client)` — pulls `holidays/holidays.duckdb` (a no-op if already cached
  locally, same as every other `pull_warehouse()` call in this project) and reads every date out
  of `fact_holidays`; returns an empty set, not an error, if that warehouse doesn't exist yet
  (e.g. before `scrape_holidays.py` has ever run).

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

- Depend on `buckets-init` completing successfully, so the buckets exist before any script tries
  to use them.
- Get `BUCKETS_ENDPOINT` overridden to `http://buckets:9000` in `docker-compose.yml` —
  `.env`'s `http://localhost:9000` only resolves for scripts run directly on the host, not from
  inside another container; `.env` itself is untouched, and `BUCKETS_ROOT_USER`/
  `BUCKETS_ROOT_PASSWORD` still come from there via the same `${...}` interpolation the `buckets`
  service uses.
- Share `DAGSTER_HOME=/opt/dagster/dagster_home`, bind-mounted to `./data/dagster_home` (same
  bind-mount pattern as `./data/buckets` for `buckets`), so schedule state and run history
  survive container restarts instead of resetting every time.
- Bind-mount `./data/warehouse` the same way, so `pull_warehouse()`'s "skip the download if a
  local `.duckdb` copy already exists" cache behaves consistently across restarts instead of
  silently re-downloading everything each time the container is recreated.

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
`cse-scraped/reports/` and loads rows into a DuckDB warehouse synced with
`cse-extracted`:

```bash
uv run python -m app.extract.extract_reports
```

What it does, in order:

1. Downloads `cse-extracted/reports.duckdb` to `data/warehouse/reports.duckdb` if
   no local copy exists yet (so a fresh clone/machine picks up prior history instead of
   starting empty and re-extracting everything).
2. Lists every PDF under `cse-scraped/reports/`, and skips any already recorded in the
   warehouse's `_ingested_reports` tracking table.
3. For each new PDF: downloads its bytes from the bucket and inserts rows into three tables —
   `fact_prices`, `fact_transactions`, `fact_index`.
4. If anything new was ingested, uploads the updated `reports.duckdb` back to
   `cse-extracted`. Bucket versioning keeps the previous copy recoverable.

> **Note:** there's no parallel/multiprocess mode for the daily extractor. DuckDB is a
> single-writer embedded database — multiple processes can't safely insert into the same local
> `.duckdb` file concurrently. At this project's scale (a few thousand daily bulletins total),
> running sequentially is fine; PDF parsing and the network fetch dominate the time, not the
> DB insert.

### 3. News scraping (`backend/app/scrape/scrape_boursenews.py`)

```bash
uv run python -m app.scrape.scrape_boursenews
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
   the article-body fields left `NULL`, so it doesn't silently disappear. Every fetched URL
   (successful or not) is also recorded in an `_ingested_articles` tracking table via the same
   `ensure_ingested_table`/`mark_ingested` helpers the extractors use — a second, standardized
   record of what's been attempted, alongside (not instead of) the `articles.url` dedup above.
5. Uploads `boursenews.duckdb` back to `cse-scraped/news/`.

### 4. Market normalization (`backend/app/transform/process_market.py`)

```bash
uv run python -m app.transform.process_market
```

`ProcessMarket.get_market()` pulls `cse-extracted/reports.duckdb` read-only and joins
prices with transactions, detects and backdates bonus-share events, normalizes prices for
par-value splits and bonus shares, and computes market-cap/turnover/dominance/spread metrics.
`save_market()` then writes the result as table `fact_market` in `cse-ready/market.duckdb` —
overwriting it (`CREATE OR REPLACE TABLE`) rather than appending, since the full history is
recomputed from `reports.duckdb` on every run, not incrementally extended.

`get_orders(df_market)` takes that `fact_market` result and produces `fact_orders` — the same
individual-transaction rows as `reports.duckdb`'s `fact_transactions` (`asset`, `price`,
`quantity`, `quantity_mad`, `number_of_contracts`, `market`, `date`), but with `price` and
`quantity` normalized by the same per-`(asset, date)` ratio `fact_market`'s `close` was adjusted
by (derived from `close` / raw close, so it's automatically consistent with whatever split/bonus
adjustment `get_market()` actually applied — both split and bonus events adjust `quantity`,
inversely to `price`). `quantity_mad` is left as originally recorded, since it's the actual MAD
value exchanged at the time and `price x quantity` is invariant under the adjustment.
`save_orders()` writes it to the same `market.duckdb` as `fact_orders`. Run this daily, after
`extract_reports.py`, so `market.duckdb` reflects the latest bulletin.

### 5. Market holidays (`backend/app/scrape/scrape_holidays.py`)

```bash
uv run python -m app.scrape.scrape_holidays
```

Scrapes `market-data/jours-feries`, which embeds the exchange's holiday calendar as JSON in the
page's `drupalSettings` script tag (a plain GET, no browser).

1. Parses `drupalSettings.boursenova.holidays` into `fact_holidays` (`date`, `label` — French,
   `nature` — `"Fixe"` or `"Lunaire"`, `is_confirmed`, plus `scraped_at` for bookkeeping).
2. The page only ever returns the **current** year's calendar — there's no year query param
   support — and lunar-holiday dates start `is_confirmed = false`, getting confirmed later in the
   year. So each run deletes that year's existing rows and re-inserts the fresh batch (a
   per-year replace), preserving any prior years' rows already collected by earlier runs.
3. Writes to `holidays/holidays.duckdb` in `cse-scraped`, uploaded back only if rows were parsed.

Also runnable by hand, but on `monthly_schedule` via the `scrape_holidays` asset — see
"Orchestration" above. Also worth noting: `daily_schedule` depends on
this warehouse (via `should_run_daily` in `schedule_utils.py`) to know which
dates to skip, so a fresh install with no `fact_holidays` rows yet just means that schedule
never skips a day until this script has run once.

---

## Web dashboard

`web/` is a small [Reflex](https://reflex.dev) (Python full-stack, compiles to React) dashboard
that visualizes the warehouses the pipeline above produces. It's a separate app from the backend — its own `requirements.txt` (`pandas`, `duckdb`, `plotly`, `reflex`) and its own virtual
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
