# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Python data toolkit for **Bourse de Casablanca** (Casablanca Stock Exchange). It downloads official
PDF bulletins into a local folder, scrapes boursenews.ma articles, extracts everything into
PostgreSQL, and normalizes/transforms the result into analysis-ready tables. A small scheduler
worker runs the pipeline.

## Restructure in progress

The repo is being migrated, one step at a time, to a frontend → backend → database design. Each
step is committed straight to the `restructure` branch (no pull requests; `main` stays untouched
until the owner says otherwise), and the owner pulls and tests it locally. The target: a React +
TypeScript + Vite frontend, a FastAPI backend (read API plus the ingestion worker), and
PostgreSQL, with raw files in a local folder. Data scope is exactly three components: (1) prices —
OHLC + transactions from the daily bulletins only; (2) fundamentals — the owner's own
financial-statement PDFs, with labeled pages/bboxes extracted by a vision model; (3) news —
boursenews.ma only. TradingView (OHLCV via `tvdatafeed`, which is no longer public, and
fundamentals), the live-market quotes and Le Boursier news were removed; don't bring them back
unless the owner asks (they're recoverable from git history).

Done: step 1 moved `src` → `backend/app/` and `tests/` → `backend/tests/`; step 2 added PostgreSQL
(`db` compose service, SQLAlchemy models, Alembic) and a one-time DuckDB import; step 3 moved every
pipeline script to Postgres; step 5 moved raw PDFs from object storage to `data/raw/` and replaced
Dagster with `backend/app/worker.py`, deleting the object storage (Silo buckets, boto3), Dagster
and the one-time import; step 6 added the FastAPI read API (`backend/app/api/`,
`backend/app/services/`) and the React frontend (`frontend/`) with its first page, the market
overview, then the asset list and asset detail pages, then the indices pages, then the news
pages, then the old dashboard's remaining charts (overview movers, market map and market activity,
the sectors page, and the asset page's returns, risk, trading and correlation charts). Next: the
fundamentals pipeline with its labeling page. At the very end, remove all old code
(including `web/`) from the repo. Delete a one-time script (and its test) once the owner has run
it and confirmed the result.

Scripts touch the database only through `backend/app/db/ops.py`'s helpers (`read_frame`,
`insert_frame`, `replace_frame`, `count_rows`, `already_ingested`, `mark_ingested`, `to_records`)
and the engine from `backend/app/db/session.py`'s `get_engine()`, which reads `DATABASE_URL`.
Each script's `run(engine, ...)`/`main()` takes or builds an engine and wraps every write in
`engine.begin()`, so a failure rolls back the whole unit (one PDF, one batch of articles).

Schema changes go through Alembic: edit `models.py`, then `uv run alembic revision --autogenerate
-m "..."` and strip the generated `# ###` comment lines. Tests needing Postgres are marked
`postgres`, use the `pg_engine` fixture in `tests/conftest.py` (upgrade to head, downgrade to
base after), and read `TEST_DATABASE_URL` (skipped when unset; CI sets it with a `postgres:17`
service). `pytest-socket` allows only `127.0.0.1`/`localhost` and unix sockets.

## Setup & commands

```bash
cd backend                    # all backend commands run from here; .env, data/ and logs/ stay at the repo root
uv sync                       # install deps from pyproject.toml / uv.lock (Python >=3.12)
docker compose up -d --build  # (from the repo root) bring up Postgres, the worker, the API (:8000) and the frontend (:3000)
uv run pytest                 # run the test suite (mocked HTTP; Postgres tests need TEST_DATABASE_URL)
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

`backend/tests/` mirrors `backend/app/` (`tests/api/`, `tests/db/`, `tests/extract/`, `tests/scrape/`,
`tests/services/`, `tests/transform/`, plus `tests/test_constants.py`, `tests/test_log.py`, `tests/test_worker.py`).
Anything that reads or writes a table runs against a real Postgres through `pg_engine` (no
database mocking); anything that reads or writes raw files uses pytest's `tmp_path`, passed in as
the `raw_path`/`reports_path` argument. HTTP is mocked with `responses` — never a real endpoint or
network call. Transform tests build small synthetic DataFrames by hand and call the
`ProcessMarket` methods directly (via `__new__`, bypassing `__init__`'s database load). CI
(`.github/workflows/ci.yml`) runs backend lint + tests on push/PR to `main` and `restructure`, with a
`postgres:17` service, no docker-compose and no real credentials, plus a `frontend` job
(`npm ci`, `npm run lint`, `npm test`, `npm run build`).

### Pipeline scripts (run as modules from `backend/`, not files)

```bash
python -m app.scrape.scrape_reports      # download daily bulletin PDFs -> data/raw/reports/
python -m app.extract.extract_reports    # parse PDFs -> bulletin_prices/bulletin_transactions/bulletin_index
python -m app.extract.extract_reports --redo-from 2026-11-16   # forget and re-extract PDFs from that date on
python -m app.extract.extract_reports --redo-all   # forget and re-extract every PDF
python -m app.scrape.scrape_boursenews   # boursenews.ma articles -> news_articles
python -m app.scrape.scrape_holidays     # market holiday calendar -> holidays
python -m app.transform.process_market   # normalize daily prices -> market_daily/market_orders
python -m app.worker                     # run the scheduler (or `daily`/`monthly` to run one job now)
```

Each can be run directly on the host. The `worker` compose service runs them on a schedule — see
"Worker" below and README.md.

## Architecture

The pipeline has stages, each its own subpackage under `backend/app/`, all writing to the
Postgres tables in `backend/app/db/models.py`, plus the worker that schedules them:

1. **`backend/app/scrape/`** — `scrape_reports.py` downloads bulletin PDFs as-is into
   `data/raw/reports/YYYY-MM-DD_daily_report.pdf` (`RAW_PATH / REPORTS_DIR`), writing a `.tmp`
   sibling and renaming it into place, and skips dates whose file already exists; it has no
   database table. It looks back to the 20th of the previous month.
   The news scraper, `scrape_boursenews.py`, parses listing/article pages inline and inserts
   straight into `news_articles` (`url` primary key, `ON CONFLICT DO NOTHING`) plus
   `ingested_articles`, since there's no separate raw-then-extract step for scraped HTML.
   `scrape_holidays.py` also parses inline, with no extract step: a plain GET of
   `https://www.casablanca-bourse.com/market-data/jours-feries` embeds the calendar as JSON in a
   `drupalSettings` script tag (`drupalSettings.boursenova.holidays`), which it parses into the `holidays` table. The
   page only ever exposes the current year's calendar (no year query param support — tested and
   confirmed), and lunar-holiday dates start `is_confirmed: false` and get confirmed later in the
   year, so each run deletes that year's existing rows and re-inserts the fresh batch, scoped by year — this preserves
   prior years' rows collected by earlier runs rather than overwriting the whole table.
2. **`backend/app/extract/`** — parses raw bulletin PDFs (`pdfplumber`) from `data/raw/reports/`
   into `bulletin_prices`, `bulletin_transactions` and `bulletin_index`. A PDF's key is its path
   relative to `RAW_PATH` (`reports/<file>.pdf`, the same string the old bucket keys used, so the
   imported `ingested_reports` rows still match). Idempotent: `extract_reports.py` skips keys
   already in `ingested_reports` (`pending_keys`), and `extract_one_pdf` writes one PDF's rows and
   its `ingested_reports` row in a single transaction, so a PDF that fails to parse leaves nothing
   behind and is retried next run. Every stock row of the prices table is kept: `canonical_asset`
   names it from `ASSETS`/`REMOVED_ASSETS` by ISIN, else keeps the bulletin's name (or the ISIN);
   rows whose name starts with one of `NON_STOCK_PREFIXES` (`2L`) aren't stocks and are dropped.
   Transactions are kept for those known names plus that day's price names. `canonical_index`
   maps old index names to today's: `INDEX_NAME_CHANGE` (`MSI 20` → `MASI 20`), then the
   `INDEX_PREFIX` (`ASSURANCES` → `MASI ASSURANCES`, for bulletins printed before the sector
   indices got the prefix), matching on `index_key` (`&` read as `ET`, as older bulletins wrote
   it; case, accents, spaces and punctuation ignored); unprefixed sector lines are dropped from a
   bulletin that already prints prefixed ones.
3. **`backend/app/transform/`** — `ProcessMarket` in `process_market.py`. Its `__init__(engine=None)`
   loads `assets`, `bulletin_prices`, `bulletin_transactions` and `bulletin_index` into pandas
   (raising if `assets` is empty) and produces cleaned/joined DataFrames (splits, bonus shares,
   market-cap dominance, etc). Its `main()` runs it as a daily pipeline step, replacing (not
   appending — the full result is recomputed each run) its output tables:
   - `ProcessMarket.save_market()` → `market_daily`, and `ProcessMarket.save_orders()` →
     `market_orders` (the `bulletin_transactions` rows with `price`/`quantity` normalized by the
     same per-`(asset, date)` ratio `market_daily`'s `close` was, derived from `close` / raw close
     so it can never drift out of sync with whatever `get_market()` actually did), and
     `ProcessMarket.save_corporate_actions()` → `corporate_actions`, built by
     `get_corporate_actions(df_market)` from what `get_market()` kept on the instance
     (`df_daily`, `share_events`, `bonus_events`): one row per split, bonus issue, share exchange,
     capital increase/reduction, minor (`no_price_effect`) or unclassified (`review`) change,
     `listing`/`delisting` (first/last session in the bulletins) and `name_change`/`isin_change`
     (from the dated `NAME_CHANGE`/`ISIN_CHANGE`, for assets in the data). `asset`/`symbol` are
     the name and ticker at the time (walked back through `NAME_CHANGE`/`SYMBOL_CHANGE`), and
     `current_asset`/`current_symbol` today's, to join with `market_daily`; with before/after values,
     `share_ratio`, `price_factor` (the adjustment actually applied, from adjusted/raw close) and an
     English `description` written to be read alone (by Omar or an LLM). A bonus issue replaces the
     capital increase the classifier sees on its detachment date. Normalization scales each asset
     to its own last session, so assets that left the bulletins keep adjusted prices. Run
     `python -m app.transform.process_market` after `extract_reports.py`.
   The `assets` table (symbol, name, sector, ...) replaced the old `info.csv`; it was filled once
   by the removed DuckDB import, then by the one-time additions below, and nothing in the repo
   writes it.
4. **`backend/app/worker.py`** — an APScheduler 3 `BlockingScheduler` (in-memory job store) with
   two cron jobs in `Africa/Casablanca` time (`tzdata` is a dependency so this works on Windows
   too): `daily` at `0 18 * * *` and `monthly` at `0 0 1 * *`. `daily_job(day=None)` checks
   `is_trading_day(day, get_holiday_dates(engine))` (weekday `< 5` and not in the `holidays`
   table; an empty table skips nothing), then runs `run_prices()` (`scrape_reports` →
   `extract_reports` → `process_market`, stopping at the first failure) and `run_news()`
   (`scrape_boursenews`). Both are `@logged(suppress=True)`, so a failure in prices doesn't stop
   news and never kills the worker. `monthly_job()` runs `scrape_holidays`. Missed runs aren't
   replayed; the next run catches up because each step picks up whatever is pending.
   `python -m app.worker daily|monthly` runs one job immediately and exits.
5. **`backend/app/api/` + `backend/app/services/`** — the read-only FastAPI app
   (`uvicorn app.api.main:app`). Routes sit in `api/routes/<area>.py` under the `/api` prefix,
   return Pydantic models from `api/schemas.py`, and take the engine via
   `Annotated[Engine, Depends(get_db_engine)]` (`api/deps.py`, an `lru_cache`d `get_engine()`).
   Routes stay thin: queries and calculations go in `services/<area>.py` as plain functions taking
   an `Engine`, aggregating in SQL where possible. Tests: `tests/services/` call the service
   functions against `pg_engine`; `tests/api/` use `fastapi.testclient.TestClient` (needs the
   `httpx2` dev dependency) through the `client` fixture in `tests/api/conftest.py`, which sets
   `app.dependency_overrides[get_db_engine] = lambda: pg_engine`.
   Current routes: `/api/health`, `/api/market/overview`, `/api/market/daily`,
   `/api/market/activity`, `/api/market/concentration`, `/api/assets`,
   `/api/assets/{symbol}` and its `/daily`, `/trades`, `/volume-profile` and `/correlations`,
   `/api/sectors/market-cap`, `/api/sectors/traded-value`, `/api/sectors/returns`, `/api/indices`,
   `/api/indices/history?names=...`, `/api/indices/performance`, `/api/news` (paged, newest first,
   with `q`/`category`/`tag`), `/api/news/filters` and `/api/news/{id}` (the MD5 of the article's
   URL). `news_articles.date` is the scraped text, so `services/news.py`'s `parse_news_date` reads
   French dates at request time to sort; an unreadable date sorts last. Indices are split into
   `BROAD_INDEXES` and `SECTOR_INDEXES` in `constants.py` (`INDEXES` is both). Assets are keyed by
   `market_daily.symbol` (rows without one are left out); `market_orders` has no symbol, so trades
   are matched through the asset names `market_daily` has for that symbol. Percent fields
   (`pct_change`, `market_weight`) are returned as percentages, not fractions.
6. **`frontend/`** — React 19 + TypeScript + Vite 8, charts with Recharts, linted by oxlint,
   tested by vitest. It only talks to `/api/...` (nginx proxy in Docker, Vite proxy to
   `API_URL`/`localhost:8000` in dev). Routing is `react-router` (`BrowserRouter` in `App.tsx`;
   nginx falls back to `index.html`). `src/api.ts` holds typed fetchers, `src/useApi.ts` a small
   fetch hook (it keeps the last data while a new request loads; pages that change their subject,
   like the asset page, remount with a `key` instead), `src/pages/` one component per page,
   `src/components/` shared pieces
   (`TimeSeriesChart` has the legend, tooltip and "Show table" view; `RankedBarChart` and
   `Heatmap` have their own table views), and pure helpers in
   `src/series.ts`/`src/format.ts`/`src/table.ts`/`src/indices.ts`/`src/news.ts`/`src/analytics.ts`
   (asset returns, drawdown, volatility, Sharpe)/`src/sectors.ts`/`src/colors.ts` (OKLab color
   mixing for the heatmaps and the market map) with `*.test.ts` beside them. The news filters live in the address bar (`useSearchParams`).
   Range and moving-average filters are computed client-side from the daily rows. Chart colors live
   in `src/theme.ts`; the accent `#338ced`, context gray `#5d6a85` and the five `CATEGORICAL`
   series colors (fixed order, each compared index keeps its slot when another is removed) were
   validated against the `#111b2e` panel. Magnitude heatmaps use one hue each (`SEQUENTIAL_BLUE`,
   `SEQUENTIAL_ORANGE`, dark to light on the dark panel) and signed values use `DIVERGING`
   (red, gray `#383838` at zero, blue). Same no-comments rule as the backend.
7. **`web/`** — the old [Reflex](https://reflex.dev) dashboard. It reads DuckDB snapshots the
   pipeline no longer produces (its sync script was deleted with object storage), so it's stale
   and every chart worth keeping has been ported (not its MASI candlestick, which needs index OHLC
   the bulletins don't have, nor the ticker tape and sector badges); it gets deleted in the final
   cleanup. It has its own `requirements.txt`/virtualenv,
   entirely separate from `backend/pyproject.toml`/`backend/.venv` — never install its
   dependencies into the backend venv or vice versa.

`backend/app/constants.py` is the single source of truth for domain data everything else depends on:
the paths `ROOT_PATH`/`RAW_PATH`/`REPORTS_DIR`, official asset name/ISIN/ticker change history
(`NAME_CHANGE`, `ISIN_CHANGE`, `SYMBOL_CHANGE`, each `old: (new, "YYYY-MM-DD")`, the date being
data, not a comment), share exchange ratios (`SHARE_EXCHANGES`), the current
`ASSETS`/`REMOVED_ASSETS` listing, MASI index and sector names (and old index names:
`INDEX_PREFIX`, `INDEX_NAME_CHANGE`), and the PDF section-title strings
(`TABLE_TITLES_DAILY`, keyed `PRICES`/`TRANSACTIONS`/`INDEX`) parsers match against — including
duplicated-letter variants, since some bulletin PDFs extract text with doubled characters. When
bulletin parsing breaks, check here first: a renamed company, changed ISIN, or new sector likely
needs an entry added to one of these dicts rather than a code change in the parser itself.

A stock missing from `ASSETS`/`REMOVED_ASSETS` is still extracted, under the bulletin's name and
with no symbol (it counts in market totals but not in the API's asset list), so a new listing or a
rename needs its `constants.py` entry *and* an `assets` table row (symbol, sector), then
`python -m app.extract.extract_reports --redo-from YYYY-MM-DD` (which deletes the bulletin rows and
`ingested_reports` keys from that date on and extracts those PDFs again) and `process_market`.
One-time scripts, since deleted (see git history), did this in December 2026 for the November 2026
IPOs (JET ENERGY `NRJ`, LAPROPHAN `LPH`), the upcoming WATEC (`WTC`) and LABEL VIE becoming
LABEL VIE GROUPE (symbol LBV becomes LBG, and its history is renamed in place), and added the
`REMOVED_ASSETS` stocks to `assets` (symbols from public listings, sectors copied from a listed
peer with the same code; LYDEC and NEXANS MAROC got the closest current sector, ELC and IBE, since
theirs no longer exist).

`process_market` infers splits from par-value changes and bonus shares from a price drop followed
by a matching share-count rise, but it can't infer a merger's exchange ratio: a share-count drop
with an unchanged par value reads as a capital reduction, which doesn't touch prices. So a merger
or share consolidation gets a `SHARE_EXCHANGES` entry, `asset: (first day, old shares, new shares)`
(LABEL VIE GROUPE: 11 LABEL VIE shares became 8 on 2026-12-15). From the first session on or after
that day, it replaces whatever event was detected there and scales earlier prices by old/new and
earlier volumes and share counts by new/old, like a split. Rerun `process_market` after adding one.

Every script under `backend/app/scrape`, `backend/app/extract`, and `backend/app/transform` also defines its own
URLs, file names and other literals as top-of-file constants (table names come from the models,
never string literals) — a plain constant for a static string (e.g. `PDF_PATTERN = "*.pdf"`), or
a top-level `lambda` for a name that needs an argument (e.g. `REPORT_FILE = lambda date_str:
f"{date_str}_daily_report.pdf"` in `scrape_reports.py`). This is separate from
`backend/app/constants.py`'s project-wide data above — these are per-script literals, kept local
to the file that owns them, so none is ever typed more than once within the same script.

### Local data and Docker

`data/` and `logs/` are gitignored. `data/raw/reports/` holds the bulletin PDFs (the source of
truth for prices); Postgres data lives in the `pgdata` named volume. A fresh clone needs a real
`.env` (`POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`) and
`docker compose up -d --build` before any script will run.

`docker-compose.yml` has four services: `db` (`postgres:17`, port 5432, healthcheck), `api`
(same image as the worker, `uvicorn` on port 8000, its own `DATABASE_URL` to `db:5432`),
`frontend` (`frontend/Dockerfile`: Node build, then nginx on port 3000 proxying `/api/` to
`api:8000`, looked up through Docker's DNS at `127.0.0.11` on each request rather than once at
startup, so a rebuilt `api` container with a new IP doesn't leave nginx answering 502) and `worker`
(built from `backend/Dockerfile` — `python:3.12-slim` + `uv sync --no-dev`, repo root as build
context, `WORKDIR /app/backend`, so `ROOT_PATH` resolves to `/app`). The worker waits for `db` to
be healthy, runs `alembic upgrade head`, then `python -m app.worker`. It gets its own
`DATABASE_URL` pointing at `db:5432` (built from the `POSTGRES_*` values, since `.env`'s
`localhost` only resolves on the host) and bind-mounts `./data/raw` and `./logs`, so files land in
the same folders as when scripts run on the host. It sets `dns: [1.1.1.1, 8.8.8.8]` because Docker Desktop on
the owner's Windows/WSL machine failed to resolve outside hostnames inside the container.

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
