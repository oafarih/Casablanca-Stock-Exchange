# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Python data toolkit for **Bourse de Casablanca** (Casablanca Stock Exchange). It scrapes official
PDF bulletins and boursenews.ma articles, extracts them into DuckDB warehouses, and
normalizes/transforms the result into analysis-ready dataframes. Everything is driven by object
storage (S3-compatible), not local files — see "Storage backend" below before touching any script.

## Restructure in progress

The repo is being migrated, one PR per step, to a frontend → backend → database design: a React +
TypeScript + Vite frontend, a FastAPI backend (read API plus an ingestion worker with a simple
scheduler replacing Dagster), and PostgreSQL replacing the DuckDB-on-buckets warehouses, with raw
files in a local folder. Data scope is exactly three components: (1) prices — OHLC + transactions
from the daily bulletins only; (2)
fundamentals — the owner's own financial-statement PDFs, with labeled pages/bboxes extracted by a
vision model; (3) news — boursenews.ma only. TradingView (OHLCV via `tvdatafeed`, which is no longer public, and
fundamentals), the live-market quotes and Le Boursier news were removed; don't bring them back
unless the owner asks (they're recoverable from git history). Step 1 moved `src` → `backend/app/` and `tests/` →
`backend/tests/`; step 2 added PostgreSQL (`db` compose
service, SQLAlchemy models in `backend/app/db/models.py`, Alembic migrations in
`backend/migrations/`, and `python -m app.db.import_duckdb`, which empties and refills every
Postgres table from the DuckDB warehouses and `info.csv`). The pipeline scripts described below
still read and write DuckDB; moving them to Postgres is step 3.

Schema changes go through Alembic: edit `models.py`, then `uv run alembic revision --autogenerate
-m "..."` and strip the generated `# ###` comment lines. Tests needing Postgres are marked
`postgres`, use the `pg_engine` fixture in `tests/db/conftest.py` (upgrade to head, downgrade to
base after), and read `TEST_DATABASE_URL` (skipped when unset; CI sets it with a `postgres:17`
service). `pytest-socket` allows only `127.0.0.1`/`localhost` and unix sockets.

## Setup & commands

```bash
cd backend                    # all backend commands run from here; .env, data/ and logs/ stay at the repo root
uv sync                       # install deps from pyproject.toml / uv.lock (Python >=3.12)
docker compose up -d --build  # (from the repo root) bring up the object store + Dagster (required before running any scrape/extract/transform script)
uv run pytest                 # run the test suite (mocked S3/duckdb; Postgres tests need TEST_DATABASE_URL)
uv run alembic upgrade head   # create/upgrade the Postgres tables (needs DATABASE_URL in .env)
uv run ruff check .           # lint
```

Don't run `uv run ruff format .` or add it back to CI: this codebase intentionally indents
multi-line function/method signatures one level deeper than `ruff format`'s default style (the
parameter list at `def`'s indent + 8, the closing `) -> ReturnType:` at `def`'s indent + 4), and
`ruff format` has no configuration knob for that — running it would reformat every multi-line
signature back to single-indent. `ruff check` (the linter, not the formatter) doesn't flag this
either way, since indentation rules (`E1xx`) aren't in this project's enabled rule set.

This codebase also has no comments or docstrings: don't add explanatory `#` comments anywhere —
the only comments that belong in this codebase are linter directives such as `# noqa: E402` —
and don't add docstrings, module-level or on any function/method, however short.

`backend/tests/` mirrors `backend/app/` (`tests/storage/`, `tests/extract/`, `tests/scrape/`, `tests/transform/`,
plus `tests/test_constants.py`). Storage/scrape/extract tests mock S3 with `moto` (`mock_aws`,
autouse fixtures in `tests/conftest.py`) and HTTP with `responses` — never a real endpoint or
network call. Transform tests build small synthetic DataFrames by hand and call the
`ProcessMarket` methods directly (via `__new__`, bypassing `__init__`'s S3
pull). CI (`.github/workflows/ci.yml`) runs lint + tests on push/PR to
`main`, with no docker-compose and no real credentials.

### Pipeline scripts (run as modules from `backend/`, not files)

```bash
python -m app.scrape.scrape_reports      # download daily bulletin PDFs -> cse-scraped
python -m app.extract.extract_reports    # parse PDFs -> reports.duckdb -> cse-extracted
python -m app.scrape.scrape_boursenews   # boursenews.ma articles -> boursenews.duckdb -> cse-scraped
python -m app.scrape.scrape_holidays     # market holiday calendar -> holidays.duckdb -> cse-scraped
python -m app.transform.process_market      # normalize daily prices -> market.duckdb -> cse-ready
```

Each of the above can still be run directly on the host as shown. They're also orchestrated by
Dagster (`backend/app/orchestration/`) as containerized, scheduled jobs — see "Orchestration" below and
README.md for the full setup.

Full step-by-step usage, bucket layout, and the `.env` variables the buckets container needs
(`BUCKETS_ROOT_USER`, `BUCKETS_ROOT_PASSWORD`, `BUCKETS_ENDPOINT`) are documented in `README.md` —
read it before changing anything storage-related.

## Architecture

The pipeline has four stages, each its own subpackage under `backend/app/`, and each stage's DuckDB
warehouse lives in a different bucket, plus a fifth subpackage that orchestrates them:

1. **`backend/app/scrape/`** — fetches raw source material and uploads it as-is to `cse-scraped`
   (bulletin PDFs under `reports/`).
   The exception is the news scraper, `scrape_boursenews.py`, which parses listing/article pages
   inline and stores the result directly as a DuckDB warehouse (`boursenews.duckdb`, table
   `articles` plus an `_ingested_articles` tracking table) under `news/`, since there's no
   separate raw-then-extract step for scraped HTML. `scrape_reports.py` has no DuckDB warehouse
   at all and dedups purely via `object_exists()`/re-upload, without the `_ingested_*` pattern.
   `scrape_holidays.py` also parses inline, with no extract step: a plain GET of
   `https://www.casablanca-bourse.com/market-data/jours-feries` embeds the calendar as JSON in a
   `drupalSettings` script tag (`drupalSettings.boursenova.holidays`), which it parses into `fact_holidays` in `holidays.duckdb` (`holidays/holidays.duckdb` under `cse-scraped`). The
   page only ever exposes the current year's calendar (no year query param support — tested and
   confirmed), and lunar-holiday dates start `is_confirmed: false` and get confirmed later in the
   year, so each run deletes that year's existing rows and re-inserts the fresh batch, scoped by year — this preserves
   prior years' rows collected by earlier runs rather than overwriting the whole table.
2. **`backend/app/extract/`** — parses raw bulletin PDFs (`pdfplumber`) into typed DuckDB fact tables.
   Idempotent: `extract_reports.py` tracks what it has already ingested in `_ingested_reports`, via the shared `ensure_ingested_table`/
   `already_ingested`/`mark_ingested` helpers in `backend/app/storage/warehouse.py`, and only processes
   new source files per run. The news scraper under `backend/app/scrape/` uses the same three helpers
   for an `_ingested_articles` table, alongside (not instead of) its `articles.url` PRIMARY KEY
   dedup — see point 1 above.
3. **`backend/app/storage/`** — the sync layer everything else depends on:
   - `client.py`: `get_client()` builds the boto3 S3 client from `.env`; import this rather than
     constructing a client anywhere else.
   - `warehouse.py`: `pull_warehouse()`/`push_warehouse()` — DuckDB is embedded/single-writer, so
     the pattern is "download the whole `.duckdb` file locally, work on it, upload it back",
     not a live connection to the bucket. Every extract/transform script starts with
     `pull_warehouse()` and, if it added rows, ends with `push_warehouse()`. `warehouse.py` also
     has the generic `ensure_ingested_table`/`already_ingested`/`mark_ingested` helpers described
     in point 2.
4. **`backend/app/transform/`** — `ProcessMarket` in `process_market.py`, which pulls a warehouse read-only and
   produces cleaned/joined pandas DataFrames (splits, bonus shares, market-cap dominance, etc) for
   use from notebooks/analysis code. It also writes its output back out, with a `main()` for
   running as a daily pipeline step, overwriting (not appending — the full result is recomputed
   from source warehouses each run) its own warehouse in `cse-ready`:
   - `ProcessMarket.save_market()` → `market.duckdb` (table `fact_market`), and
     `ProcessMarket.save_orders()` → the same `market.duckdb` (table `fact_orders` — the
     `reports.duckdb` `fact_transactions` rows with `price`/`quantity` normalized by the same
     per-`(asset, date)` ratio `fact_market`'s `close` was, derived from `close` / raw close so
     it can never drift out of sync with whatever `get_market()` actually did). Run
     `python -m app.transform.process_market` after `extract_reports.py`.
5. **`backend/app/orchestration/`** — Dagster wiring, not a pipeline stage of its own. `assets.py` has one
   `@asset` per script, each just calling that script's `main()`; `deps=` on the asset encodes the
   real dependency graph (`extract_reports` on `scrape_reports`, `process_market` on
   `extract_reports`) — not the flat execution order the schedules
   happen to run in. `definitions.py` groups those into two jobs, each on a `ScheduleDefinition`
   in `Africa/Casablanca` time, all `DefaultScheduleStatus.RUNNING`:
   - `daily_pipeline` (the 4 daily assets — `scrape_holidays` is deliberately not among
     them), on `daily_schedule` at `0 18 * * *`.
   - `monthly_pipeline` (`scrape_holidays` alone, monthly since the exchange only ever publishes
     one calendar per year), on `monthly_schedule` at `0 0 1 * *`.
   `daily_schedule` passes `should_execute=` (a `ScheduleDefinition`
   parameter, not a cron feature) pointing at `should_run_daily` in
   `backend/app/orchestration/schedule_utils.py`, since cron alone can't express "skip on the exchange's
   holiday dates" (it also handles weekends, though a plain `1-5` day-of-week cron field could
   have done that part alone — keeping both checks in one Python predicate avoids splitting the
   "is this a trading day" logic between cron syntax and code). `is_trading_day(day,
   holiday_dates)` is the predicate (weekday `< 5` and not in the holiday set). It reads
   `context.scheduled_execution_time` (the tick's nominal time, not
   wall-clock `datetime.now()`, so evaluation is deterministic) and call `get_holiday_dates()`,
   which pulls `holidays.duckdb` (a no-op once cached locally, same as every other
   `pull_warehouse()` call) and reads `fact_holidays` — an empty set, not an error, if that
   warehouse doesn't exist yet (e.g. before `scrape_holidays.py` has ever run). `monthly_schedule`
   has no `should_execute`; it always runs on its cron tick.
6. **`web/`** — a separate [Reflex](https://reflex.dev) dashboard app that visualizes the
   warehouses the backend pipeline produces. It is not part of the backend pipeline or Dagster
   orchestration (no `@asset`, no schedule) and has its own `requirements.txt`/virtualenv,
   entirely separate from `backend/pyproject.toml`/`backend/.venv` — never install its
   dependencies into the backend venv or vice versa. It will be replaced by the React frontend. It never reads object storage or a warehouse
   live: `web/sync/sync_warehouses.py` downloads read-only local snapshots into `web/data/`
   (`info.csv`/`market.duckdb`/`ohlcv.duckdb` from `cse-ready` — `ohlcv.duckdb` is a leftover of the
   removed TradingView scraper — and `holidays.duckdb` from `cse-scraped/holidays/`), and `web/app/data.py`
   loads those local files into module-level pandas DataFrames once at import — so a running
   `reflex run` process needs restarting after a fresh sync to see new data; there's no live query
   per page load. See "Web dashboard" in README.md for the app's internal layout
   (`app/analytics/` vs `app/components/`) and which pages are wired up so far.

`backend/app/constants.py` is the single source of truth for domain data everything else depends on:
bucket names, official asset name/ISIN change history (`NAME_CHANGE`, `ISIN_CHANGE`), the current
`ASSETS`/`REMOVED_ASSETS` listing, MASI index and sector names, and the PDF section-title strings
(`TABLE_TITLES_DAILY`, keyed `PRICES`/`TRANSACTIONS`/`INDEX`) parsers match against — including
duplicated-letter variants, since some bulletin PDFs extract text with doubled characters. When
bulletin parsing breaks, check here first: a renamed company, changed ISIN, or new sector likely
needs an entry added to one of these dicts rather than a code change in the parser itself.

`SYMBOLS_INDUSTRY` in `constants.py` maps each symbol to an industry (`Banking`, `Insurance`,
`Real_Estate`, `Other`); it's kept for the upcoming PDF-based fundamentals, since statement layouts
differ by industry.

Every script under `backend/app/scrape`, `backend/app/extract`, and `backend/app/transform` also defines its own
warehouse name, DuckDB table/dataframe names, and object-storage bucket keys as top-of-file
constants — a plain constant for a static string (e.g. `FACT_PRICES = "fact_prices"`), or a
top-level `lambda` for a key that needs an argument (e.g. `REPORT_KEY = lambda
date_str: f"reports/{date_str}_daily_report.pdf"` in `scrape_reports.py`). This is separate
from `backend/app/constants.py`'s project-wide domain data above — these are per-script literals, kept
local to the file that owns that name, so no table name or bucket key is ever typed as a literal
string more than once within the same script.

### Storage backend

Object storage (Silo, an actively-maintained MinIO fork, via `pgsty/silo` — see README for why
not MinIO CE) runs in Docker, bind-mounted to `./data/buckets` so data survives container
restarts/rebuilds. Three buckets, each versioned:

| Bucket | Holds |
|---|---|
| `cse-scraped` | Raw bulletin PDFs under `reports/` (immutable source of truth), plus `news/boursenews.duckdb` — scraped news articles, and `holidays/holidays.duckdb` (`fact_holidays`) from `scrape_holidays.py`. |
| `cse-extracted` | `reports.duckdb` (`fact_prices`, `fact_transactions`, `fact_index`) — structured-but-unvalidated extraction from daily PDFs. |
| `cse-ready` | `info.csv` (symbol manifest `process_market.py` reads), `market.duckdb` (tables `fact_market` — normalized daily prices — and `fact_orders` — normalized individual transactions — both from `process_market.py`). |

`data/` is gitignored entirely — `data/warehouse/`, `data/buckets/`, `data/dagster_home/` are all
local working state, not committed. A fresh clone needs
`docker compose up -d` plus a real `.env` before any script will run; `pull_warehouse()` calls
will otherwise start from an empty database rather than failing, so a missing `.env`/container is
more likely to surface as "why is my data empty" than as an explicit error — check `.env` and
`docker compose ps` first when debugging that.

### Orchestration

`docker compose up -d --build` also brings up `dagster-webserver` (UI on `localhost:3000`) and
`dagster-daemon` (evaluates the two schedules and actually launches runs — the webserver alone
doesn't). Both build from `backend/Dockerfile` (`python:3.12-slim` + `uv sync --no-dev`, no browser),
with the repo root as build context and `WORKDIR /app/backend`, so `ROOT_PATH` resolves to `/app`
and the `./data/warehouse:/app/data/warehouse` bind mount lines up. Both depend on `buckets-init`
finishing successfully.

Both containers get `BUCKETS_ENDPOINT` overridden to `http://buckets:9000` in
`docker-compose.yml` (`.env`'s `http://localhost:9000` only resolves for scripts run on the host)
and share `DAGSTER_HOME=/opt/dagster/dagster_home`,
bind-mounted to `./data/dagster_home` so schedule state and run history survive restarts, same as
`./data/warehouse` is bind-mounted in so `pull_warehouse()`'s local-file cache behaves the same
inside the container as on the host.

### Logging

Logging is done only through the `@logged` decorator in `backend/app/log.py` (loguru). Pipeline
files contain only their logic: never add `import logging`, `from loguru import logger`, log calls
or logging setup to them. Decorate the functions worth tracing instead (`@logged`,
`@logged(level="DEBUG")` for chatty per-item helpers, `@logged(suppress=True)` where a loop must
carry on past one item's failure, which replaces a `try/except: log` block). The decorator logs
start, done with duration and a short result summary, and failures with their traceback. When
something needs reporting, return it so the decorator shows it. Console level is `INFO` (or
`LOG_LEVEL`); a `DEBUG` file goes to `logs/<entry_script>/log_<yyyy-mm-dd_HH-mm>.log`, 10 newest
kept. `tests/conftest.py` removes the sinks so tests write no log files.

## Notebooks

The many top-level `.ipynb` files are exploratory/analysis notebooks, not part of the
pipeline — they're gitignored (`*.ipynb` in `.gitignore`) and exist only locally. Don't treat them
as a source of architectural truth; `backend/app/` is.
