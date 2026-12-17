# Casablanca Stock Exchange — data toolkit

Python utilities to collect and normalize market data for **Bourse de Casablanca** (Casablanca Stock Exchange): official daily PDF bulletins from the exchange's media site, structured DuckDB extracts, optional daily OHLCV history via TradingView, scraped boursenews.ma news articles, and a derived market-normalization warehouse.

> **Restructure in progress.** The project is moving to a frontend → backend → database design (React frontend, FastAPI backend with an ingestion worker, PostgreSQL). Step 1 moved the pipeline into `backend/` and dropped the TradingView fundamentals and Le Boursier sources. Until the later steps land, everything below still runs on DuckDB files in object storage, orchestrated by Dagster.

---

## What this project does

| Stage | Role |
|--------|------|
| **Download PDFs** | Fetches official French daily bulletins (`BCFR_YYYYMMDD`) from [Casablanca Bourse media](https://media.casablanca-bourse.com/), uploaded straight to object storage. |
| **Extract tables** | Parses those PDFs with `pdfplumber` and loads structured rows into a DuckDB warehouse (prices, transactions, index closes). |
| **TradingView OHLCV** *(optional)* | Pulls daily bars for listed symbols and indices using [`tvdatafeed`](https://github.com/rongardF/tvdatafeed), driven by an `info.csv` manifest, into two more DuckDB warehouses (stocks, indices). |
| **News scraping** | Scrapes boursenews.ma market articles and stores them, deduplicated by URL, in a DuckDB warehouse. |
| **Live market data** | Scrapes the exchange's own live-market pages (intraday quotes and today's transactions), filtered to symbols in `info.csv`, into a DuckDB warehouse — runs every 15 minutes during trading hours. |
| **Market holidays** | Scrapes the exchange's current-year holiday calendar (fixed and lunar dates, confirmation status) into a DuckDB warehouse, driving which dates the daily/live schedules skip — runs monthly. |
| **Market normalization** | Rebuilds a clean, split/bonus-share-adjusted OHLCV table (with market-cap and dominance metrics) from the extracted daily bulletins into a `market.duckdb` warehouse. |

The codebase encodes the exchange's naming conventions (listed companies, MASI family indices, sectors, segments) in `backend/app/constants.py` so parsers can validate and align rows with official terminology.

---

## Project layout

```
.
├── backend/
│   ├── app/
│   │   ├── constants.py            # domain data shared across every stage — see below
│   │   ├── logging_config.py       # setup_logging() — console + rotating file handler, see "Logging"
│   │   ├── scrape/
│   │   │   ├── scrape_reports.py      # downloads daily bulletin PDFs
│   │   │   ├── scrape_ohlcv.py        # TradingView OHLCV history
│   │   │   ├── scrape_boursenews.py   # boursenews.ma news articles
│   │   │   ├── scrape_live_market.py  # live quotes + today's transactions (live_schedule, every 15 min)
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
│   │       └── definitions.py  # daily_pipeline / monthly_pipeline / live_pipeline jobs + schedules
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

- `backend/app/constants.py` — bucket names, official asset name/ISIN change history, the current listed-asset roster, MASI index and sector names, PDF section-title strings parsers match against (`TABLE_TITLES_DAILY`, keyed `PRICES`/`TRANSACTIONS`/`INDEX`), and `SYMBOLS_INDUSTRY` (symbol → `Banking`/`Insurance`/`Real_Estate`/`Other`), kept for the upcoming PDF-based fundamentals. Each script under `scrape/`/`extract/`/`transform/` additionally defines its *own* warehouse-name/table-name/bucket-key constants at the top of the file — see "Logging" below for the parallel `setup_logging()` convention.
- `backend/app/logging_config.py` — `setup_logging(name)`, called as the first line of every script's `main()`. See "Logging" below.
- `backend/app/scrape/` — fetches raw source material and uploads it as-is to `cse-scraped`, except the news scraper, `scrape_live_market.py`, and `scrape_holidays.py`, which parse pages inline and store the result directly as a DuckDB warehouse (no separate extract step).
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
  `cse-extracted`, `ohlcv.duckdb` / `market.duckdb` ↔ `cse-ready`,
  `boursenews.duckdb` / `live_market.duckdb` / `holidays.duckdb` ↔
  `cse-scraped` (under `news/`, `live/`, and `holidays/` respectively). See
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
| `cse-scraped` | Raw daily bulletin PDFs under `reports/` (immutable source of truth); `news/boursenews.duckdb` — scraped boursenews.ma articles; `live/live_market.duckdb` (tables `fact_live_actions`, `fact_live_transactions`) — intraday quotes and today's transactions from `scrape_live_market.py`; and `holidays/holidays.duckdb` (table `fact_holidays`) — the exchange's holiday calendar from `scrape_holidays.py`. |
| `cse-extracted` | `reports.duckdb` (tables `fact_prices`, `fact_transactions`, `fact_index`) — structured-but-unvalidated tables extracted from the daily PDFs. |
| `cse-ready` | `ohlcv.duckdb` (tables `fact_stock` and `fact_index`) and `info.csv` — TradingView OHLCV history and the symbol manifest that drives it; `market.duckdb` (tables `fact_market` and `fact_orders`) — normalized daily OHLCV/market-cap/dominance metrics and split/bonus-normalized individual transactions from `process_market.py`. |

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

## Orchestration

The pipeline scripts under "Usage" below can be run by hand, but `docker compose up -d --build`
also brings up [Dagster](https://dagster.io) to run them on a schedule, in Docker so the same
setup works on macOS, Windows, and eventually a cloud server. Dagster UI:
**http://localhost:3000** — the Deployment tab shows all three schedules as `RUNNING`, and you can
trigger any job manually from there.

### What's scheduled

Three jobs, all in `Africa/Casablanca` time, defined in `backend/app/orchestration/definitions.py`:

| Job | Schedule | Cron | Assets |
|---|---|---|---|
| `daily_pipeline` | `daily_schedule` | `0 18 * * *` — daily at 18:00, skipped on weekends/holidays | `scrape_reports`, `scrape_ohlcv`, `scrape_boursenews`, `extract_reports`, `process_market` |
| `monthly_pipeline` | `monthly_schedule` | `0 0 1 * *` — midnight on the 1st | `scrape_holidays` |
| `live_pipeline` | `live_schedule` | `*/15 * * * *` — every 15 min, restricted to 10:00–15:45 on trading days | `scrape_live_market` |

`backend/app/orchestration/assets.py` has one `@asset` per script; each asset's body is just a call to
that script's existing `main()` — no logic lives in the orchestration layer itself. The real
dependency graph is encoded via each asset's `deps=`, not just execution order, so Dagster's
lineage view reflects how the data actually flows:

- `extract_reports` depends on `scrape_reports` (needs the PDFs it uploads).
- `process_market` depends on `extract_reports` (needs `reports.duckdb`).

`scrape_ohlcv` and `scrape_boursenews` have no dependencies on each other or on anything else, so
Dagster runs them in parallel within `daily_pipeline`. `scrape_holidays` rides its own monthly
cadence, since the exchange only ever publishes one holiday calendar per year.

### Skipping weekends and holidays

`daily_schedule` and `live_schedule` can't rely on cron alone to skip the exchange's holiday
dates — cron has no way to consult a database — so both pass `should_execute=` (a
`ScheduleDefinition` parameter Dagster evaluates on every tick, separate from the cron trigger
itself) pointing at `should_run_daily`/`should_run_live` in `backend/app/orchestration/schedule_utils.py`.
Both build on one shared predicate:

- `is_trading_day(day, holiday_dates)` — `True` if `day` is a weekday (Mon–Fri) and not in
  `holiday_dates`.
- `get_holiday_dates(client)` — pulls `holidays/holidays.duckdb` (a no-op if already cached
  locally, same as every other `pull_warehouse()` call in this project) and reads every date out
  of `fact_holidays`; returns an empty set, not an error, if that warehouse doesn't exist yet
  (e.g. before `scrape_holidays.py` has ever run).

`should_run_daily` checks `is_trading_day` against the tick's date; `should_run_live` does the
same plus requires the tick's time to fall within `10:00–15:45`. The exchange's real trading
hours are `09:30`–`15:30`, but the live-market feed itself runs ~15 minutes delayed, so this
window adds a 30-minute buffer before open and a 15-minute buffer after close (covering the
delay plus late post-close corrections) instead of matching the trading hours exactly. Both read
`context.scheduled_execution_time` — the schedule's nominal tick time, not wall-clock
`datetime.now()` — so evaluation is deterministic regardless of when the daemon actually gets
around to it. `monthly_schedule` has no `should_execute`; it always runs on its cron tick.

Since `live_schedule`'s cron ticks every 15 minutes all day, every day, most of those ticks get
skipped by `should_execute` outside the 10:00–15:45 trading-day window — that's expected, not a
sign anything's wrong; check the Dagster UI's tick history for a run of "skipped" ticks with a
`should_execute function ... returned false` message rather than treating them as failures.

### Containers

Both `dagster-webserver` and `dagster-daemon` build from `backend/Dockerfile`
(`python:3.12-slim`, `uv sync --no-dev`; no browser is needed any more since the Selenium-based
sources were removed), with the repo root as build context so `/app/data` lines up with `ROOT_PATH`. `dagster-webserver` only serves the UI and lets you
trigger runs by hand; `dagster-daemon` is what actually evaluates the three schedules and launches
runs — both need to be up for scheduled runs to happen.

`tvdatafeed` (a `scrape_ohlcv.py` dependency, not on PyPI) is pinned in `pyproject.toml` as a git
dependency, so `uv sync --no-dev` in the `Dockerfile` has to clone that commit from GitHub during
the build. On networks that interfere with git's protocol v2 ref negotiation (a follow-up POST
after the initial GET; some routers/firewalls block or mangle only that step, leaving plain GETs
untouched), that clone fails with `fatal: could not read Username for 'https://github.com':
terminal prompts disabled` even though the repo is public — git ends up trying to prompt for
credentials it doesn't need and never gets. The `Dockerfile` works around this with `git config
--global protocol.version 1` right before `uv sync --no-dev`, which forces the older, single-GET
protocol. If `uv sync` hits the same error run directly on the host, the same fix applies there:
`git config --global protocol.version 1`.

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

Every pipeline script logs through the stdlib `logging` module, configured once by
`setup_logging("<script_name>")` in `backend/app/logging_config.py` — no new dependency. Each script
calls it as the first line of its `main()`:

```python
def main() -> None:
    setup_logging("scrape_reports")
    ...
```

This sets up two handlers on the root logger:

| Handler | Level | Destination |
|---|---|---|
| Console (`StreamHandler`) | `INFO`, or the `LOG_LEVEL` env var if set | stdout |
| File (`FileHandler`) | `DEBUG` always | `logs/<script_name>/log_<yyyy-mm-dd_HH-MM>.log` — one new file per run |

Each run gets its own file (named after the date/hour/minute it started), rather than every run
appending to one shared file — no more digging through a single log to find where one execution
ended and the next began. `setup_logging`'s second parameter, `max_files` (default 10), caps how
many log files pile up per script: once a script's `logs/<script_name>/` folder is at the cap,
starting a new run deletes that folder's oldest file first.

`logs/` is gitignored, the same as `data/`. Want to see the `logger.debug(...)` calls a script
makes (e.g. `scrape_reports.py`'s "Already exists"/"Doesn't exist" per-date skip messages, normally
invisible on the console) without digging through the file?

```bash
LOG_LEVEL=DEBUG uv run python -m app.scrape.scrape_reports
```

`setup_logging` is idempotent — it checks whether the root logger already has handlers before
adding more, so calling it twice in the same process (Dagster can reuse a process across assets)
never duplicates log lines; whichever script's `main()` runs first in a given process is the one
whose name becomes the log file for the rest of that process's lifetime. It also raises
`boto3`/`botocore`/`s3transfer`/`urllib3`/`pdfminer` to `WARNING`,
since those libraries' own `DEBUG` output (`pdfminer` especially, via `pdfplumber` during
`extract_reports.py`'s PDF parsing) would otherwise fill the rotating file with third-party noise
before the application's own lines ever get there.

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

### 3. TradingView OHLCV history (`backend/app/scrape/scrape_ohlcv.py`)

```bash
uv run python -m app.scrape.scrape_ohlcv
```

Reads `cse-ready/info.csv` straight from the bucket (columns: `exchange`, `symbol`, `type`,
`asset`, `sector`, `sector_abbreviation` — `type` is `stock` or `index`) to know which
symbols to pull, so this always runs against the shared canonical manifest, including on a
machine that's never run any script before. Then:

1. Downloads `cse-ready/ohlcv.duckdb` to `data/warehouse/` if no local copy exists yet.
2. For each symbol, pulls daily bars via `tvDatafeed` into whichever table matches its
   `type` — `fact_stock` or `fact_index`, both shaped
   `(symbol, exchange, asset, time, open, high, low, close, volume)`. The first pull for a
   symbol requests `n_bars=5000`; later runs compute `n_bars` from the latest date already on
   file for that symbol, so only new trading days are fetched. Existing rows for any
   overlapping dates are deleted and reinserted rather than duplicated.
3. Uploads `ohlcv.duckdb` back to `cse-ready` — only if at least one symbol actually got
   new rows this run.

If `cse-ready/info.csv` doesn't exist yet, this fails fast with a clear error. And since this
reads the bucket copy, editing your local `info.csv` has no effect on the next `scrape_ohlcv.py`
run until it's re-uploaded to the bucket.

### 4. News scraping (`backend/app/scrape/scrape_boursenews.py`)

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

### 5. Market normalization (`backend/app/transform/process_market.py`)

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

### 6. Live market data (`backend/app/scrape/scrape_live_market.py`)

```bash
uv run python -m app.scrape.scrape_live_market
```

Scrapes two pages on the exchange's own site: `live-market/actions/` (per-symbol intraday
quotes) and `live-market/transactions` (today's individual trades). Both embed their full data
as JSON directly in the page's `drupalSettings` script tag on a plain GET — no Selenium, and no
HTTP pagination despite the transactions page showing a "many pages" table in the browser; that's
a client-side pager slicing data that's already all been fetched in one request.

1. Reads `cse-ready/info.csv`, keeps rows where `type == "stock"` (via `scrape_ohlcv.py`'s
   `load_info_csv()`), and filters both scraped tables down to that symbol set.
2. `fact_live_actions` — one row per symbol per run (`open`, `high`, `low`, `close`, `reference`,
   `change_pct`, bid/ask, volume, market cap, etc, plus `scraped_at` and `session_status`). Pure
   append: every run adds a new timestamped snapshot, building an intraday time series — no
   dedup, no upsert.
3. `fact_live_transactions` — one row per trade (`symbol`, `price`, `quantity`, `turnover_mad`,
   `trade_time`, `market`). Individual trades carry no unique ID, and identical-looking fills
   (same symbol/price/quantity/timestamp) are common enough in the raw data — seen 15+ times in a
   row from a single large order matched against many counter-orders — that a composite dedup key
   would silently drop real trades. Instead, since the page always returns the *full* current
   day's transactions, each run deletes that day's existing rows and re-inserts the fresh batch
   (same pattern as `scrape_ohlcv.py`'s `upsert_symbol_data`), leaving prior days untouched.
4. Both tables live in `live/live_market.duckdb` in `cse-scraped`, uploaded back only if either
   fetch produced rows.

Also runnable by hand, but on `live_schedule` (every 15 minutes, 10:00–15:45 on trading days) via
the `scrape_live_market` asset — see "Orchestration" above.

### 7. Market holidays (`backend/app/scrape/scrape_holidays.py`)

```bash
uv run python -m app.scrape.scrape_holidays
```

Scrapes `market-data/jours-feries`, which embeds the exchange's holiday calendar as JSON in the
page's `drupalSettings` script tag (same technique as `scrape_live_market.py` — no Selenium).

1. Parses `drupalSettings.boursenova.holidays` into `fact_holidays` (`date`, `label` — French,
   `nature` — `"Fixe"` or `"Lunaire"`, `is_confirmed`, plus `scraped_at` for bookkeeping).
2. The page only ever returns the **current** year's calendar — there's no year query param
   support — and lunar-holiday dates start `is_confirmed = false`, getting confirmed later in the
   year. So each run deletes that year's existing rows and re-inserts the fresh batch (same
   per-period-replace pattern as `fact_live_transactions`, scoped by year instead of by day),
   preserving any prior years' rows already collected by earlier runs.
3. Writes to `holidays/holidays.duckdb` in `cse-scraped`, uploaded back only if rows were parsed.

Also runnable by hand, but on `monthly_schedule` via the `scrape_holidays` asset — see
"Orchestration" above. Also worth noting: `daily_schedule` and `live_schedule` both depend on
this warehouse (via `should_run_daily`/`should_run_live` in `schedule_utils.py`) to know which
dates to skip, so a fresh install with no `fact_holidays` rows yet just means those two schedules
never skip a day until this script has run once.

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
| `python -m sync.sync_warehouses` (full) | `info.csv`, `market.duckdb`, `ohlcv.duckdb` from `cse-ready`; `holidays.duckdb` from `cse-scraped/holidays/`; plus `name_changes.csv`/`isin_changes.csv`, written from `backend/app/constants.py`'s `NAME_CHANGE`/`ISIN_CHANGE` rather than downloaded. |
| `python -m sync.sync_warehouses --live-only` | Just `live_market.duckdb` from `cse-scraped/live/` — meant to run on the same every-15-minutes trading-hours cadence as `scrape_live_market.py`. |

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
