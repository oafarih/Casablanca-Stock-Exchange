# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Python data toolkit for **Bourse de Casablanca** (Casablanca Stock Exchange). It scrapes official
PDF bulletins and TradingView data, extracts them into DuckDB warehouses, and normalizes/transforms
the result into analysis-ready dataframes. Everything is driven by object storage (S3-compatible),
not local files — see "Storage backend" below before touching any script.

## Setup & commands

```bash
uv sync                       # install deps from pyproject.toml / uv.lock (Python >=3.12)
docker compose up -d --build  # bring up the object store + Dagster (required before running any scrape/extract/transform script)
uv run pytest                 # run the test suite (mocked S3/duckdb, no docker/network needed)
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

`tests/` mirrors `src/` (`tests/storage/`, `tests/extract/`, `tests/scrape/`, `tests/transform/`,
plus `tests/test_constants.py`). Storage/scrape/extract tests mock S3 with `moto` (`mock_aws`,
autouse fixtures in `tests/conftest.py`) and HTTP with `responses` — never a real endpoint or
network call. Transform tests build small synthetic DataFrames by hand and call the
`ProcessMarket`/`ProcessFundamental` methods directly (via `__new__`, bypassing `__init__`'s S3
pull). Tests that launch a real Selenium/Chrome session are marked `@pytest.mark.selenium` and
excluded from the default run (`-m 'not selenium'` in `pyproject.toml`); run them explicitly with
`uv run pytest -m selenium`. CI (`.github/workflows/ci.yml`) runs lint + tests on push/PR to
`main`, with no docker-compose and no real credentials.

### Pipeline scripts (run as modules, not files)

```bash
python -m src.scrape.scrape_reports      # download daily bulletin PDFs -> cse-scraped
python -m src.extract.extract_reports    # parse PDFs -> reports.duckdb -> cse-extracted
python -m src.scrape.scrape_ohlcv        # TradingView OHLCV -> ohlcv.duckdb -> cse-ready
python -m src.scrape.scrape_financials   # Selenium/TradingView financials JSON -> cse-scraped
python -m src.extract.extract_financials # parse financials JSON -> financials.duckdb -> cse-extracted
python -m src.scrape.scrape_boursenews   # boursenews.ma articles -> boursenews.duckdb -> cse-scraped
python -m src.scrape.scrape_leboursier   # medias24.com "Le Boursier" articles -> leboursier.duckdb -> cse-scraped
python -m src.scrape.scrape_live_market  # live quotes + transactions -> live_market.duckdb -> cse-scraped
python -m src.scrape.scrape_holidays     # market holiday calendar -> holidays.duckdb -> cse-scraped
python -m src.transform.process_market      # normalize daily prices -> market.duckdb -> cse-ready
python -m src.transform.process_fundamental # fundamentals + KPI ratios -> fundamental.duckdb -> cse-ready
```

Each of the above can still be run directly on the host as shown. They're also orchestrated by
Dagster (`src/orchestration/`) as containerized, scheduled jobs — see "Orchestration" below and
README.md for the full setup.

Full step-by-step usage, bucket layout, and the `.env` variables the buckets container needs
(`BUCKETS_ROOT_USER`, `BUCKETS_ROOT_PASSWORD`, `BUCKETS_ENDPOINT`) are documented in `README.md` —
read it before changing anything storage-related.

## Architecture

The pipeline has four stages, each its own subpackage under `src/`, and each stage's DuckDB
warehouse lives in a different bucket, plus a fifth subpackage that orchestrates them:

1. **`src/scrape/`** — fetches raw source material and uploads it as-is to `cse-scraped`
   (bulletin PDFs under `reports/`; TradingView financials JSON under `financials/`).
   The exception is the news scrapers, `scrape_boursenews.py` and `scrape_leboursier.py`, which
   parse listing/article pages inline and store the result directly as a DuckDB warehouse
   (`boursenews.duckdb` / `leboursier.duckdb`, table `articles` plus an `_ingested_articles`
   tracking table) under `news/`, since there's no separate raw-then-extract step for scraped
   HTML. medias24.com (leboursier) sits behind a Cloudflare JS challenge that blocks plain
   `requests`, so that one uses a short-lived Selenium/Chrome session per listing page plus the
   WordPress REST API (not Cloudflare-gated) for article bodies — see the "News scraping"
   sections in README.md for why. `scrape_reports.py` and `scrape_financials.py` have no DuckDB
   warehouse at all and dedup purely via `object_exists()`/re-upload; `scrape_ohlcv.py` dedups
   incrementally per `(Symbol, Date)` directly against its own fact tables (`fact_stock`,
   `fact_index`) — none of the three use the `_ingested_*` pattern. `scrape_live_market.py` also
   parses inline rather than doing a separate extract step: both `https://www.casablanca-bourse.com/live-market/actions/`
   and `.../transactions` embed their full data as JSON in a `drupalSettings` script tag on a
   plain GET (no Selenium, no pagination — the "many pages" on the transactions page is a
   client-side pager over data that's already all loaded in one request), which it parses into
   `live_market.duckdb` (`live/live_market.duckdb` under `cse-scraped`), filtering both tables to
   symbols present in `cse-ready/info.csv` (`type == "stock"`, via `scrape_ohlcv.py`'s
   `load_info_csv()`). Its two tables don't share a storage model: `fact_live_actions` is a pure
   time-series append (`scraped_at` per run, captured in `Africa/Casablanca` local time rather
   than UTC so it lines up with the exchange's own trading-hours clock — no dedup — each run is a
   new intraday snapshot), while `fact_live_transactions` deletes and re-inserts each day's rows
   on every run (like
   `scrape_ohlcv.py`'s `upsert_symbol_data`) rather than deduping per-trade, since individual
   trades carry no unique ID and genuinely identical fills (same symbol/price/quantity/timestamp)
   are common enough in the raw data that a composite key would silently drop real trades.
   `scrape_holidays.py` follows the same embedded-JSON, no-extract-step pattern for
   `https://www.casablanca-bourse.com/market-data/jours-feries` (`drupalSettings.boursenova.holidays`)
   into `fact_holidays` in `holidays.duckdb` (`holidays/holidays.duckdb` under `cse-scraped`). The
   page only ever exposes the current year's calendar (no year query param support — tested and
   confirmed), and lunar-holiday dates start `is_confirmed: false` and get confirmed later in the
   year, so each run deletes that year's existing rows and re-inserts the fresh batch, same
   per-period-replace pattern as `fact_live_transactions`, just scoped by year — this preserves
   prior years' rows collected by earlier runs rather than overwriting the whole table.
2. **`src/extract/`** — parses raw files (`pdfplumber` for PDFs, `json`/`pandas` for TradingView
   dumps) into typed DuckDB fact tables. Idempotent: each extractor tracks what it has already
   ingested in an `_ingested_*` table (`_ingested_reports` for `extract_reports.py`,
   `_ingested_financials` for `extract_financials.py`), via the shared `ensure_ingested_table`/
   `already_ingested`/`mark_ingested` helpers in `src/storage/warehouse.py`, and only processes
   new source files per run. The two news scrapers under `src/scrape/` use the same three helpers
   for an `_ingested_articles` table, alongside (not instead of) their `articles.url` PRIMARY KEY
   dedup — see point 1 above.
3. **`src/storage/`** — the sync layer everything else depends on:
   - `client.py`: `get_client()` builds the boto3 S3 client from `.env`; import this rather than
     constructing a client anywhere else.
   - `warehouse.py`: `pull_warehouse()`/`push_warehouse()` — DuckDB is embedded/single-writer, so
     the pattern is "download the whole `.duckdb` file locally, work on it, upload it back",
     not a live connection to the bucket. Every extract/transform script starts with
     `pull_warehouse()` and, if it added rows, ends with `push_warehouse()`. `warehouse.py` also
     has the generic `ensure_ingested_table`/`already_ingested`/`mark_ingested` helpers described
     in point 2.
4. **`src/transform/`** — classes (`ProcessMarket` in `process_market.py`, `ProcessFundamental` in
   `process_fundamental.py`) that pull a warehouse read-only and produce cleaned/joined pandas
   DataFrames (splits, bonus shares, market-cap dominance, KPI ratios, etc) for use from
   notebooks/analysis code. Both also write their output back out, each with a `main()` for
   running as a daily pipeline step, overwriting (not appending — the full result is recomputed
   from source warehouses each run) their own warehouse in `cse-ready`:
   - `ProcessMarket.save_market()` → `market.duckdb` (table `fact_market`), and
     `ProcessMarket.save_orders()` → the same `market.duckdb` (table `fact_orders` — the
     `reports.duckdb` `fact_transactions` rows with `price`/`quantity` normalized by the same
     per-`(asset, date)` ratio `fact_market`'s `close` was, derived from `close` / raw close so
     it can never drift out of sync with whatever `get_market()` actually did). Run
     `python -m src.transform.process_market` after `extract_reports.py`.
   - `ProcessFundamental.save_fundamentals()` → `fundamental.duckdb` (income
     statement/balance sheet/cash flow tables plus component breakdowns, and `fact_kpis` — one
     row per `symbol`, latest fiscal period only). Its market-based KPIs (P/E, P/S, EV/S, dividend
     yield, etc, computed in `process_market_data()`) read `market.duckdb`, so run
     `python -m src.transform.process_fundamental` after `process_market.py`.
5. **`src/orchestration/`** — Dagster wiring, not a pipeline stage of its own. `assets.py` has one
   `@asset` per script, each just calling that script's `main()`; `deps=` on the asset encodes the
   real dependency graph (`extract_reports` on `scrape_reports`, `process_market` on
   `extract_reports`, `process_fundamental` on both `process_market` and `extract_financials`,
   `extract_financials` on `scrape_financials`) — not the flat execution order the schedules
   happen to run in. `definitions.py` groups those into three jobs, each on a `ScheduleDefinition`
   in `Africa/Casablanca` time, all `DefaultScheduleStatus.RUNNING`:
   - `daily_pipeline` (the 7 daily assets — `scrape_live_market` and `scrape_holidays` are
     deliberately not among them), on `daily_schedule` at `0 18 * * *`.
   - `monthly_pipeline` (`scrape_financials` → `extract_financials`, plus `scrape_holidays`,
     which has no dependency on the other two but rides the same monthly cadence since the
     exchange only ever publishes one calendar per year), on `monthly_schedule` at `0 0 1 * *`.
   - `live_pipeline` (`scrape_live_market` alone), on `live_schedule` at `*/15 * * * *` — ticks
     every 15 minutes all day, every day.
   `daily_schedule` and `live_schedule` both pass `should_execute=` (a `ScheduleDefinition`
   parameter, not a cron feature) pointing at `should_run_daily`/`should_run_live` in the new
   `src/orchestration/schedule_utils.py`, since cron alone can't express "skip on the exchange's
   holiday dates" (it also handles weekends, though a plain `1-5` day-of-week cron field could
   have done that part alone — keeping both checks in one Python predicate avoids splitting the
   "is this a trading day" logic between cron syntax and code). `is_trading_day(day,
   holiday_dates)` is the shared predicate (weekday `< 5` and not in the holiday set);
   `should_run_live` additionally requires `context.scheduled_execution_time` to fall within
   `10:00–15:45` — the exchange's real trading hours are `09:30`–`15:30`, but the live-market
   feed itself runs ~15 minutes delayed, so this window adds a 30-minute buffer before open and a
   15-minute buffer after close (covering the delay plus late post-close corrections) rather than
   matching the trading hours exactly. Both read `context.scheduled_execution_time` (the tick's nominal time, not
   wall-clock `datetime.now()`, so evaluation is deterministic) and call `get_holiday_dates()`,
   which pulls `holidays.duckdb` (a no-op once cached locally, same as every other
   `pull_warehouse()` call) and reads `fact_holidays` — an empty set, not an error, if that
   warehouse doesn't exist yet (e.g. before `scrape_holidays.py` has ever run). `monthly_schedule`
   has no `should_execute`; it always runs on its cron tick.
6. **`web/`** — a separate [Reflex](https://reflex.dev) dashboard app that visualizes the
   warehouses the `src/` pipeline produces. It is not part of the `src/` pipeline or Dagster
   orchestration (no `@asset`, no schedule) and has its own `requirements.txt`/virtualenv,
   entirely separate from the root project's `pyproject.toml`/`.venv` — never install its
   dependencies into the root venv or vice versa. It never reads object storage or a warehouse
   live: `web/sync/sync_warehouses.py` downloads read-only local snapshots into `web/data/`
   (`info.csv`/`market.duckdb`/`fundamental.duckdb`/`ohlcv.duckdb` from `cse-ready`,
   `financials.duckdb` from `cse-extracted`, `holidays.duckdb` from `cse-scraped/holidays/`, or
   just `live_market.duckdb` from `cse-scraped/live/` with `--live-only`), and `web/app/data.py`
   loads those local files into module-level pandas DataFrames once at import — so a running
   `reflex run` process needs restarting after a fresh sync to see new data; there's no live query
   per page load. See "Web dashboard" in README.md for the app's internal layout
   (`app/analytics/` vs `app/components/`) and which pages are wired up so far.

`src/constants.py` is the single source of truth for domain data everything else depends on:
bucket names, official asset name/ISIN change history (`NAME_CHANGE`, `ISIN_CHANGE`), the current
`ASSETS`/`REMOVED_ASSETS` listing, MASI index and sector names, and the PDF section-title strings
(`TABLE_TITLES_DAILY`, keyed `PRICES`/`TRANSACTIONS`/`INDEX`) parsers match against — including
duplicated-letter variants, since some bulletin PDFs extract text with doubled characters. When
bulletin parsing breaks, check here first: a renamed company, changed ISIN, or new sector likely
needs an entry added to one of these dicts rather than a code change in the parser itself.

`INCOME_STATEMENT_COLUMNS`/`BALANCE_SHEET_COLUMNS`/`CASH_FLOW_COLUMNS` in `constants.py` are
keyed by industry (`Banking`, `Insurance`, `Real_Estate`, `Other`, from `SYMBOLS_INDUSTRY`) because
TradingView's financial line items differ by industry template — `ProcessFundamental` selects the
right column set per symbol based on this mapping.

Every script under `src/scrape`, `src/extract`, and `src/transform` also defines its own
warehouse name, DuckDB table/dataframe names, and object-storage bucket keys as top-of-file
constants — a plain constant for a static string (e.g. `FACT_PRICES = "fact_prices"`), or a
top-level `lambda` for a key that needs an argument (e.g. `REPORT_KEY = lambda
date_str: f"reports/{date_str}_daily_report.pdf"` in `scrape_reports.py`). This is separate
from `src/constants.py`'s project-wide domain data above — these are per-script literals, kept
local to the file that owns that name, so no table name or bucket key is ever typed as a literal
string more than once within the same script.

### Storage backend

Object storage (Silo, an actively-maintained MinIO fork, via `pgsty/silo` — see README for why
not MinIO CE) runs in Docker, bind-mounted to `./data/buckets` so data survives container
restarts/rebuilds. Three buckets, each versioned:

| Bucket | Holds |
|---|---|
| `cse-scraped` | Raw bulletin PDFs under `reports/` and TradingView financials JSON under `financials/` (immutable source of truth), plus `news/boursenews.duckdb` and `news/leboursier.duckdb` — scraped news articles — `live/live_market.duckdb` (`fact_live_actions`, `fact_live_transactions`) from `scrape_live_market.py`, and `holidays/holidays.duckdb` (`fact_holidays`) from `scrape_holidays.py`. |
| `cse-extracted` | `reports.duckdb` (`fact_prices`, `fact_transactions`, `fact_index`) — structured-but-unvalidated extraction from daily PDFs; `financials.duckdb` (`fact_statements`, `fact_dividends`) — parsed TradingView financials from `extract_financials.py`. |
| `cse-ready` | `ohlcv.duckdb` (`fact_stock`, `fact_index`), `info.csv` (symbol manifest driving `scrape_ohlcv.py`), `market.duckdb` (tables `fact_market` — normalized daily prices — and `fact_orders` — normalized individual transactions — both from `process_market.py`), `fundamental.duckdb` (statement tables + `fact_kpis` from `process_fundamental.py`). |

`data/` is gitignored entirely — `data/warehouse/`, `data/buckets/`, `data/dagster_home/` are all
local working state, not committed. A fresh clone needs
`docker compose up -d` plus a real `.env` before any script will run; `pull_warehouse()` calls
will otherwise start from an empty database rather than failing, so a missing `.env`/container is
more likely to surface as "why is my data empty" than as an explicit error — check `.env` and
`docker compose ps` first when debugging that.

### Orchestration

`docker compose up -d --build` also brings up `dagster-webserver` (UI on `localhost:3000`) and
`dagster-daemon` (evaluates the three schedules and actually launches runs — the webserver alone
doesn't). Both build from the root `Dockerfile` (`python:3.12-slim` + `uv sync --no-dev` + Google
Chrome stable + Xvfb), both depend on `buckets-init` finishing successfully, and both run their
command wrapped in `xvfb-run -a` via the Dockerfile's `ENTRYPOINT` — Chrome runs headful under a
virtual display, not with `--headless`, since headless Chrome fingerprints far more easily against
Cloudflare (see `scrape_leboursier.py`'s note above).

`tvdatafeed` (a `scrape_ohlcv.py` dependency) isn't on PyPI, so it's pinned in `pyproject.toml` as
a git dependency; `uv sync --no-dev` in the `Dockerfile` has to clone that commit from GitHub
during the image build. On networks that break git's protocol v2 ref negotiation (which needs a
follow-up POST after the initial GET — some routers/firewalls interfere with this while leaving
plain GETs alone), that clone fails with `fatal: could not read Username for
'https://github.com': terminal prompts disabled` even though the repo is public. The `Dockerfile`
works around this with `git config --global protocol.version 1` right before `uv sync --no-dev`,
forcing the older, single-GET protocol; if you hit the same error running `uv sync` on the host
directly, the same fix applies there: `git config --global protocol.version 1`.

Both containers get `BUCKETS_ENDPOINT` overridden to `http://buckets:9000` in
`docker-compose.yml` (`.env`'s `http://localhost:9000` only resolves for scripts run on the host)
and share `DAGSTER_HOME=/opt/dagster/dagster_home`,
bind-mounted to `./data/dagster_home` so schedule state and run history survive restarts, same as
`./data/warehouse` is bind-mounted in so `pull_warehouse()`'s local-file cache behaves the same
inside the container as on the host.

### Logging

Every script under `src/scrape`, `src/extract`, and `src/transform` calls
`setup_logging("<script_name>")` from `src/logging_config.py` as the first line of its `main()`,
and declares `logger = logging.getLogger(__name__)` at module level — stdlib `logging` only, no
new dependency. `setup_logging` is idempotent (checks whether the root logger already has
handlers before adding more), since Dagster can reuse the same process across assets and calling
it twice must not duplicate log lines. It configures two handlers on the root logger:

- A console `StreamHandler` at `INFO`, or the level named by the `LOG_LEVEL` env var if set
  (e.g. `LOG_LEVEL=DEBUG`).
- A `FileHandler` at `DEBUG`, writing to its own timestamped file per run —
  `logs/<script_name>/log_<yyyy-mm-dd_HH-MM>.log` — so two runs never share a file the way a
  single rotated file would. `logs/` is gitignored, same as `data/`. `setup_logging`'s second
  parameter, `max_files` (default 10), caps how many log files each script's subfolder keeps;
  once a subfolder is at the cap, the oldest file is deleted to make room for the new one.

It also pins `boto3`/`botocore`/`s3transfer`/`urllib3`/`pdfminer`/`selenium`/`webdriver_manager`
to `WARNING`, so those libraries' own DEBUG-level chatter (very verbose for `pdfminer` in
particular, via `pdfplumber` during `extract_reports.py`'s PDF parsing) doesn't crowd out the
application's own log lines in the rotating file.

## Notebooks

The many top-level `.ipynb` files are exploratory/analysis notebooks, not part of the
pipeline — they're gitignored (`*.ipynb` in `.gitignore`) and exist only locally. Don't treat them
as a source of architectural truth; `src/` is.
