# Standardize Logging, Ingestion Tracking, and Naming Constants Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Standardize logging (stdlib `logging`, no `print`), generalize the `_ingested` tracking pattern from `extract_daily.py` into reusable `src/storage/warehouse.py` helpers wired into every other DuckDB warehouse that makes sense, and hoist every warehouse/table/bucket-key literal in each script into a single top-of-file constant.

**Architecture:** Add `src/logging_config.py` with an idempotent `setup_logging(name)` (console `StreamHandler` + `RotatingFileHandler` on the root logger). Add `ensure_ingested_table` / `already_ingested` / `mark_ingested` to `src/storage/warehouse.py`, generalizing the exact table shape `extract_daily.py` already uses. Each script keeps its existing public function names/signatures (required by `src/orchestration/assets.py` and by the test suite) but re-implements them as thin wrappers over the generic warehouse helpers, and gets a module-level `logger = logging.getLogger(__name__)` plus a `setup_logging("<script_name>")` call as the first line of `main()`.

**Tech Stack:** Python 3.12, stdlib `logging` only (no new dependency), DuckDB, existing `moto`/`responses`-mocked pytest suite.

**Spec:** This plan's Global Constraints section below reproduces the full user spec; there is no separate spec doc.

## Global Constraints

- No `argparse` anywhere; every script stays runnable via its existing `main()` with no CLI args.
- No docstrings or comments in new/changed code, except where a comment already exists and must be preserved (e.g. `# noqa: F841` lines in the news scrapers). Do **not** add `# noqa: E731` to lambda-assigned-to-a-name lines: this project's `pyproject.toml` `[tool.ruff.lint]` does not enable `E731` (verified by running `uv run ruff check` against a lambda constant — it raises `RUF100 Unused noqa directive (non-enabled: E731)` if a noqa is present, and raises nothing if it is absent), so an `E731` noqa is always dead weight here, not a real suppression.
- Use `uv` for dependency changes — there should be none; stdlib `logging` only.
- Do not change existing function signatures that `src/orchestration/assets.py` depends on (all `main()` functions across `src/scrape`, `src/extract`, `src/transform`).
- Every warehouse name, DuckDB table/dataframe name, and object-storage bucket key referenced by a script is defined once as a top-of-file constant (plain constant for a static string, top-level `lambda` — no noqa comment, per the ruling above — for an f-string that needs an argument).
- Any `from module import (a as b, c, d)` block that mixes an aliased import with plain imports from the same module must be split into two separate `from module import (...)` statements — one for the aliased name(s), one for the rest — to satisfy `ruff check`'s `I001` (import sorting). Run `uv run ruff check <file>` after writing any such import block and fix before committing.
- `scrape_cse.py` and `scrape_financials.py` are explicitly **excluded** from the `_ingested`-table wiring (per user decision during planning): they have no DuckDB warehouse today (dedup is via S3 `object_exists()`), and no new warehouse is being introduced for them. They still get the logging conversion and the bucket-key-as-lambda treatment.
- `scrape_tv.py` is also excluded from `_ingested`-table wiring: it already dedups incrementally per `(Symbol, Date)` via `latest_date_for_symbol` + `upsert_symbol_data` directly against its fact tables, so there is no "pending item" list to skip in the way `extract_daily.py` has one. Only logging conversion applies there.
- `process_daily.py` / `process_financials.py` fully recompute and `CREATE OR REPLACE` their output tables every run (not incremental row inserts), so no `_ingested` table applies to them either — only the constants-hoisting and logging boilerplate.
- Run `uv run pytest` after every task and keep the suite green; update test files where they assert on now-relocated table names or now-changed internal dedup mechanics (called out per-task below).
- Run `uv run ruff check .` and `uv run ruff format .` at the end (Task 12).

---

## Task 1: Generic ingestion-tracking helpers in `src/storage/warehouse.py`

**Files:**
- Modify: `src/storage/warehouse.py`
- Test: `tests/storage/test_warehouse.py`

**Interfaces:**
- Produces: `ensure_ingested_table(con, table_name: str, extra_cols: dict[str, str] | None = None) -> None`, `already_ingested(con, table_name: str, source_key: str) -> bool`, `mark_ingested(con, table_name: str, source_key: str, **extra_cols) -> None`. `extra_cols` maps a column name to its DuckDB SQL type (e.g. `{"report_date": "DATE"}`). `mark_ingested`'s `**extra_cols` maps those same column names to the values to insert.

- [ ] **Step 1: Write the failing tests**

Append to `tests/storage/test_warehouse.py`:

```python
from src.storage.warehouse import already_ingested, ensure_ingested_table, mark_ingested


def test_ensure_ingested_table_is_idempotent():
    con = duckdb.connect(":memory:")
    ensure_ingested_table(con, "_ingested_test", {"report_date": "DATE"})
    ensure_ingested_table(con, "_ingested_test", {"report_date": "DATE"})
    tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    assert "_ingested_test" in tables
    con.close()


def test_ensure_ingested_table_without_extra_cols():
    con = duckdb.connect(":memory:")
    ensure_ingested_table(con, "_ingested_plain")
    mark_ingested(con, "_ingested_plain", "key-1")
    assert already_ingested(con, "_ingested_plain", "key-1") is True
    con.close()


def test_mark_ingested_and_already_ingested_round_trip():
    con = duckdb.connect(":memory:")
    ensure_ingested_table(con, "_ingested_test", {"report_date": "DATE"})
    assert already_ingested(con, "_ingested_test", "key-1") is False
    mark_ingested(con, "_ingested_test", "key-1", report_date="2025-01-01")
    assert already_ingested(con, "_ingested_test", "key-1") is True
    con.close()


def test_mark_ingested_ignores_duplicate_source_key():
    con = duckdb.connect(":memory:")
    ensure_ingested_table(con, "_ingested_test")
    mark_ingested(con, "_ingested_test", "key-1")
    mark_ingested(con, "_ingested_test", "key-1")
    count = con.execute(
        "SELECT COUNT(*) FROM _ingested_test WHERE source_key = 'key-1'"
    ).fetchone()[0]
    assert count == 1
    con.close()
```

Add `import duckdb` to the top of `tests/storage/test_warehouse.py` if not already present (it is not currently imported there — only `pull_warehouse`/`push_warehouse` are).

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/storage/test_warehouse.py -v`
Expected: FAIL with `ImportError: cannot import name 'ensure_ingested_table'`.

- [ ] **Step 3: Implement the helpers**

Modify `src/storage/warehouse.py` — add below the existing `push_warehouse`:

```python
def ensure_ingested_table(
    con, table_name: str, extra_cols: dict[str, str] | None = None
) -> None:
    extra_cols = extra_cols or {}
    extra_cols_sql = "".join(
        f"{col} {sql_type},\n            " for col, sql_type in extra_cols.items()
    )
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
            source_key VARCHAR PRIMARY KEY,
            {extra_cols_sql}ingested_at TIMESTAMP DEFAULT current_timestamp
        )
    """)


def already_ingested(con, table_name: str, source_key: str) -> bool:
    row = con.execute(
        f"SELECT 1 FROM {table_name} WHERE source_key = ?", [source_key]
    ).fetchone()
    return row is not None


def mark_ingested(con, table_name: str, source_key: str, **extra_cols) -> None:
    columns = ["source_key", *extra_cols.keys()]
    placeholders = ", ".join(["?"] * len(columns))
    con.execute(
        f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders}) "
        "ON CONFLICT (source_key) DO NOTHING",
        [source_key, *extra_cols.values()],
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/storage/test_warehouse.py -v`
Expected: PASS (all warehouse tests, old and new).

- [ ] **Step 5: Commit**

```bash
git add src/storage/warehouse.py tests/storage/test_warehouse.py
git commit -m "feat: add generic _ingested tracking helpers to warehouse.py"
```

---

## Task 2: `src/logging_config.py`

**Files:**
- Create: `src/logging_config.py`
- Modify: `.gitignore`
- Test: `tests/test_logging_config.py`

**Interfaces:**
- Consumes: `ROOT_PATH` from `src/constants.py`.
- Produces: `setup_logging(name: str) -> None`. Every other task's scripts call this as the first line of `main()`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_logging_config.py`:

```python
import logging

import src.logging_config as logging_config_module
from src.logging_config import setup_logging


def _clear_root_handlers():
    root_logger = logging.getLogger()
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)


def test_setup_logging_creates_log_file(tmp_path, monkeypatch):
    monkeypatch.setattr(logging_config_module, "LOG_DIR", tmp_path / "logs")
    _clear_root_handlers()

    setup_logging("test_script")

    assert (tmp_path / "logs" / "test_script.log").exists()
    _clear_root_handlers()


def test_setup_logging_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(logging_config_module, "LOG_DIR", tmp_path / "logs")
    _clear_root_handlers()

    setup_logging("test_script")
    handler_count = len(logging.getLogger().handlers)
    setup_logging("test_script_again")

    assert len(logging.getLogger().handlers) == handler_count
    _clear_root_handlers()


def test_setup_logging_honors_log_level_env_var(tmp_path, monkeypatch):
    monkeypatch.setattr(logging_config_module, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    _clear_root_handlers()

    setup_logging("test_script")

    console_handlers = [
        h
        for h in logging.getLogger().handlers
        if isinstance(h, logging.StreamHandler)
        and not isinstance(h, logging.FileHandler)
    ]
    assert len(console_handlers) == 1
    assert console_handlers[0].level == logging.DEBUG
    _clear_root_handlers()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_logging_config.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.logging_config'`.

- [ ] **Step 3: Implement `src/logging_config.py`**

```python
import logging
import os
from logging.handlers import RotatingFileHandler

from src.constants import ROOT_PATH

LOG_LEVEL_ENV_VAR = "LOG_LEVEL"
LOG_DIR = ROOT_PATH / "logs"
MAX_BYTES = 5 * 1024 * 1024
BACKUP_COUNT = 3
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def setup_logging(name: str) -> None:
    root_logger = logging.getLogger()
    if root_logger.handlers:
        return

    root_logger.setLevel(logging.DEBUG)
    formatter = logging.Formatter(LOG_FORMAT)

    level_name = os.environ.get(LOG_LEVEL_ENV_VAR, "INFO").upper()
    console_level = getattr(logging, level_name, logging.INFO)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(console_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        LOG_DIR / f"{name}.log", maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)
```

- [ ] **Step 4: Add `logs/` to `.gitignore`**

Modify `.gitignore`, in the `# Data` section:

```
# Data
data/
logs/
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_logging_config.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/logging_config.py tests/test_logging_config.py .gitignore
git commit -m "feat: add idempotent stdlib logging setup"
```

---

## Task 3: `src/extract/extract_daily.py` — logging + constants + ingestion wrapper

**Files:**
- Modify: `src/extract/extract_daily.py`
- Test: `tests/extract/test_extract_daily.py` (no changes expected — signatures preserved)

**Interfaces:**
- Consumes: `ensure_ingested_table`, `mark_ingested`, `already_ingested as warehouse_already_ingested` from `src/storage/warehouse.py` (Task 1); `setup_logging` from `src/logging_config.py` (Task 2).
- Produces: keeps `already_ingested(con, source_key: str) -> bool` and `ensure_tables(con) -> None` with their existing signatures, now backed by the generic helpers.

- [ ] **Step 1: Update imports and add constants**

In `src/extract/extract_daily.py`, replace:

```python
import io
import re

import duckdb
import numpy as np
import pandas as pd
import pdfplumber

from src.constants import (
    ASSETS,
    BUCKET_EXTRACTED,
    BUCKET_SCRAPED,
    INDEXES,
    ISIN_CHANGE,
    NAME_CHANGE,
    ROOT_PATH,
    SECTORS,
    TABLE_TITLES_DAILY,
)
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

WAREHOUSE_NAME = "daily_bulletins"
```

with:

```python
import io
import logging
import re

import duckdb
import numpy as np
import pandas as pd
import pdfplumber

from src.constants import (
    ASSETS,
    BUCKET_EXTRACTED,
    BUCKET_SCRAPED,
    INDEXES,
    ISIN_CHANGE,
    NAME_CHANGE,
    ROOT_PATH,
    SECTORS,
    TABLE_TITLES_DAILY,
)
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import (
    already_ingested as warehouse_already_ingested,
)
from src.storage.warehouse import (
    ensure_ingested_table,
    mark_ingested,
    pull_warehouse,
    push_warehouse,
)

WAREHOUSE_NAME = "daily_bulletins"
FACT_ASSET_OHLC = "fact_asset_ohlc"
FACT_ASSET_TRANSACTIONS = "fact_asset_transactions"
FACT_INDEX_CLOSE = "fact_index_close"
INGESTED_DAILY_TABLE = "_ingested_daily"
DAILY_BULLETINS_PREFIX = "daily_bulletins/"

logger = logging.getLogger(__name__)
```

- [ ] **Step 2: Surface the previously-dropped `_parse_warning` list**

In `process_asset_transactions`, replace:

```python
    if not rows:
        return pd.DataFrame(columns=_TRANSACTIONS_FULL_COLS)

    df = pd.DataFrame(rows)
```

with:

```python
    for asset, warn in warnings_list:
        logger.warning(f"{asset}: {warn}")

    if not rows:
        return pd.DataFrame(columns=_TRANSACTIONS_FULL_COLS)

    df = pd.DataFrame(rows)
```

- [ ] **Step 3: Rewrite `ensure_tables` / `already_ingested` on the generic helpers**

Replace:

```python
def ensure_tables(con) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS fact_asset_ohlc (
            ISIN VARCHAR,
            Asset VARCHAR,
            Number_of_Shares BIGINT,
            Sector_Abbreviation VARCHAR,
            Par_Value BIGINT,
            Open DOUBLE,
            Close DOUBLE,
            High DOUBLE,
            Low DOUBLE,
            Best_Bid DOUBLE,
            Best_Offer DOUBLE,
            Date DATE
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS fact_asset_transactions (
            Asset VARCHAR,
            Price DOUBLE,
            Quantity DOUBLE,
            Quantity_MAD DOUBLE,
            Number_of_Contracts DOUBLE,
            Market VARCHAR,
            Date DATE
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS fact_index_close (
            Asset VARCHAR,
            Close DOUBLE,
            Date DATE
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS _ingested_daily (
            source_key VARCHAR PRIMARY KEY,
            report_date DATE,
            ingested_at TIMESTAMP DEFAULT current_timestamp
        )
    """)


def already_ingested(con, source_key: str) -> bool:
    row = con.execute(
        "SELECT 1 FROM _ingested_daily WHERE source_key = ?", [source_key]
    ).fetchone()
    return row is not None
```

with:

```python
def ensure_tables(con) -> None:
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {FACT_ASSET_OHLC} (
            ISIN VARCHAR,
            Asset VARCHAR,
            Number_of_Shares BIGINT,
            Sector_Abbreviation VARCHAR,
            Par_Value BIGINT,
            Open DOUBLE,
            Close DOUBLE,
            High DOUBLE,
            Low DOUBLE,
            Best_Bid DOUBLE,
            Best_Offer DOUBLE,
            Date DATE
        )
    """)
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {FACT_ASSET_TRANSACTIONS} (
            Asset VARCHAR,
            Price DOUBLE,
            Quantity DOUBLE,
            Quantity_MAD DOUBLE,
            Number_of_Contracts DOUBLE,
            Market VARCHAR,
            Date DATE
        )
    """)
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {FACT_INDEX_CLOSE} (
            Asset VARCHAR,
            Close DOUBLE,
            Date DATE
        )
    """)
    ensure_ingested_table(con, INGESTED_DAILY_TABLE, {"report_date": "DATE"})


def already_ingested(con, source_key: str) -> bool:
    return warehouse_already_ingested(con, INGESTED_DAILY_TABLE, source_key)
```

- [ ] **Step 4: Use constants in `list_daily_pdf_keys` and `extract_one_pdf`**

Replace:

```python
    for page in paginator.paginate(Bucket=BUCKET_SCRAPED, Prefix="daily_bulletins/"):
```

with:

```python
    for page in paginator.paginate(Bucket=BUCKET_SCRAPED, Prefix=DAILY_BULLETINS_PREFIX):
```

Replace:

```python
    con.execute("INSERT INTO fact_asset_ohlc SELECT * FROM df_asset_ohlc")
    con.execute(
        "INSERT INTO fact_asset_transactions SELECT * FROM df_asset_transactions"
    )
    con.execute("INSERT INTO fact_index_close SELECT * FROM df_index_close")
    con.execute(
        "INSERT INTO _ingested_daily (source_key, report_date) VALUES (?, ?)",
        [key, date.date()],
    )
```

with:

```python
    con.execute(f"INSERT INTO {FACT_ASSET_OHLC} SELECT * FROM df_asset_ohlc")
    con.execute(
        f"INSERT INTO {FACT_ASSET_TRANSACTIONS} SELECT * FROM df_asset_transactions"
    )
    con.execute(f"INSERT INTO {FACT_INDEX_CLOSE} SELECT * FROM df_index_close")
    mark_ingested(con, INGESTED_DAILY_TABLE, key, report_date=date.date())
```

- [ ] **Step 5: Convert `main()` to logging**

Replace:

```python
def main() -> None:
    client = get_client()
    pull_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)

    con = duckdb.connect(str(ROOT_PATH / "data" / "warehouse" / f"{WAREHOUSE_NAME}.duckdb"))
    ensure_tables(con)

    keys = list_daily_pdf_keys(client)
    pending = [k for k in keys if not already_ingested(con, k)]
    print(
        f"{len(keys)} daily PDF(s) in {BUCKET_SCRAPED}/daily_bulletins/, {len(pending)} pending extraction."
    )

    ingested = 0
    for key in pending:
        try:
            extract_one_pdf(con, client, key)
            print(f"Extracted {key}")
            ingested += 1
        except Exception as e:
            print(f"Failed to extract {key}: {e}")

    con.close()

    if ingested:
        push_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)
    else:
        print("Nothing new — warehouse file not re-uploaded.")
```

with:

```python
def main() -> None:
    setup_logging("extract_daily")
    client = get_client()
    pull_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)

    con = duckdb.connect(str(ROOT_PATH / "data" / "warehouse" / f"{WAREHOUSE_NAME}.duckdb"))
    ensure_tables(con)

    keys = list_daily_pdf_keys(client)
    pending = [k for k in keys if not already_ingested(con, k)]
    logger.info(
        f"{len(keys)} daily PDF(s) in {BUCKET_SCRAPED}/{DAILY_BULLETINS_PREFIX}, "
        f"{len(pending)} pending extraction."
    )

    ingested = 0
    for key in pending:
        try:
            extract_one_pdf(con, client, key)
            logger.info(f"Extracted {key}")
            ingested += 1
        except Exception:
            logger.exception(f"Failed to extract {key}")

    con.close()

    if ingested:
        push_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)
    else:
        logger.info("Nothing new — warehouse file not re-uploaded.")
```

- [ ] **Step 6: Run tests to verify nothing broke**

Run: `uv run pytest tests/extract/test_extract_daily.py -v`
Expected: PASS, unchanged (the module still exposes `already_ingested(con, source_key)` and `ensure_tables(con)` with the same behavior; `_ingested_daily`/`fact_asset_ohlc`/etc. table names are unchanged strings).

- [ ] **Step 7: Commit**

```bash
git add src/extract/extract_daily.py
git commit -m "refactor: standardize logging and constants in extract_daily.py"
```

---

## Task 4: `src/extract/extract_financials.py` — logging + constants + ingestion wrapper

**Files:**
- Modify: `src/extract/extract_financials.py`
- Test: `tests/extract/test_extract_financials.py`

**Interfaces:**
- Consumes: same warehouse helpers as Task 3.
- Produces: keeps `already_extracted(con, symbol) -> bool`, `ensure_tables(con) -> None`, `extract_financials(con, client, symbol) -> bool`, `list_financials_symbols(client) -> list[str]` with existing signatures; `extract_financials` now also calls `mark_ingested` internally on success.

- [ ] **Step 1: Update imports and add constants**

Replace:

```python
import json

import duckdb
import pandas as pd

from src.constants import BUCKET_EXTRACTED, BUCKET_SCRAPED, ROOT_PATH
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

WAREHOUSE_NAME = "tv_financials"
```

with:

```python
import json
import logging

import duckdb
import pandas as pd

from src.constants import BUCKET_EXTRACTED, BUCKET_SCRAPED, ROOT_PATH
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import (
    already_ingested as warehouse_already_ingested,
)
from src.storage.warehouse import (
    ensure_ingested_table,
    mark_ingested,
    pull_warehouse,
    push_warehouse,
)

WAREHOUSE_NAME = "tv_financials"
FACT_FINANCIALS_STATEMENTS = "fact_financials_statements"
FACT_FINANCIALS_DIVIDENDS = "fact_financials_dividends"
TV_FINANCIALS_PREFIX = "tv_financials/"
TV_FINANCIALS_KEY = lambda symbol: f"{TV_FINANCIALS_PREFIX}{symbol}.json"
INGESTED_FINANCIALS_TABLE = "_ingested_financials"

logger = logging.getLogger(__name__)
```

- [ ] **Step 2: Rewrite `ensure_tables` / `already_extracted`**

Replace:

```python
def ensure_tables(con) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS fact_financials_statements (
            Symbol VARCHAR,
            fiscal_period VARCHAR,
            metric VARCHAR,
            value DOUBLE
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS fact_financials_dividends (
            Symbol VARCHAR,
            dividend_ex_date DATE,
            dividend_payment_date DATE,
            dividend_type VARCHAR,
            dividend_amount DOUBLE
        )
    """)


def already_extracted(con, symbol: str) -> bool:
    row = con.execute(
        "SELECT 1 FROM fact_financials_statements WHERE Symbol = ? LIMIT 1", [symbol]
    ).fetchone()
    return row is not None
```

with:

```python
def ensure_tables(con) -> None:
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {FACT_FINANCIALS_STATEMENTS} (
            Symbol VARCHAR,
            fiscal_period VARCHAR,
            metric VARCHAR,
            value DOUBLE
        )
    """)
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {FACT_FINANCIALS_DIVIDENDS} (
            Symbol VARCHAR,
            dividend_ex_date DATE,
            dividend_payment_date DATE,
            dividend_type VARCHAR,
            dividend_amount DOUBLE
        )
    """)
    ensure_ingested_table(con, INGESTED_FINANCIALS_TABLE)


def already_extracted(con, symbol: str) -> bool:
    return warehouse_already_ingested(con, INGESTED_FINANCIALS_TABLE, symbol)
```

- [ ] **Step 3: Use constants in `list_financials_symbols` and `extract_financials`**

Replace:

```python
    for page in paginator.paginate(Bucket=BUCKET_SCRAPED, Prefix="tv_financials/"):
```

with:

```python
    for page in paginator.paginate(Bucket=BUCKET_SCRAPED, Prefix=TV_FINANCIALS_PREFIX):
```

Replace:

```python
def extract_financials(con, client, symbol: str) -> bool:
    key = f"tv_financials/{symbol}.json"
```

with:

```python
def extract_financials(con, client, symbol: str) -> bool:
    key = TV_FINANCIALS_KEY(symbol)
```

Replace:

```python
    con.execute("INSERT INTO fact_financials_statements SELECT * FROM statements")
    con.execute("INSERT INTO fact_financials_dividends SELECT * FROM dividends")
    return True
```

with:

```python
    con.execute(f"INSERT INTO {FACT_FINANCIALS_STATEMENTS} SELECT * FROM statements")
    con.execute(f"INSERT INTO {FACT_FINANCIALS_DIVIDENDS} SELECT * FROM dividends")
    mark_ingested(con, INGESTED_FINANCIALS_TABLE, symbol)
    return True
```

- [ ] **Step 4: Convert `main()` to logging**

Replace:

```python
def main() -> None:
    client = get_client()
    pull_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)

    con = duckdb.connect(
        str(ROOT_PATH / "data" / "warehouse" / f"{WAREHOUSE_NAME}.duckdb")
    )
    ensure_tables(con)

    symbols = list_financials_symbols(client)
    pending = [s for s in symbols if not already_extracted(con, s)]
    print(
        f"{len(symbols)} symbol(s) in {BUCKET_SCRAPED}/tv_financials/, {len(pending)} pending extraction."
    )

    extracted = 0
    for symbol in pending:
        try:
            if extract_financials(con, client, symbol):
                print(f"Extracted {symbol}")
                extracted += 1
            else:
                print(f"{symbol}: no matching financial_data block found, skipped.")
        except Exception as e:
            print(f"Failed to extract {symbol}: {e}")

    con.close()

    if extracted:
        push_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)
    else:
        print("Nothing new — warehouse file not re-uploaded.")
```

with:

```python
def main() -> None:
    setup_logging("extract_financials")
    client = get_client()
    pull_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)

    con = duckdb.connect(
        str(ROOT_PATH / "data" / "warehouse" / f"{WAREHOUSE_NAME}.duckdb")
    )
    ensure_tables(con)

    symbols = list_financials_symbols(client)
    pending = [s for s in symbols if not already_extracted(con, s)]
    logger.info(
        f"{len(symbols)} symbol(s) in {BUCKET_SCRAPED}/{TV_FINANCIALS_PREFIX}, "
        f"{len(pending)} pending extraction."
    )

    extracted = 0
    for symbol in pending:
        try:
            if extract_financials(con, client, symbol):
                logger.info(f"Extracted {symbol}")
                extracted += 1
            else:
                logger.warning(f"{symbol}: no matching financial_data block found, skipped.")
        except Exception:
            logger.exception(f"Failed to extract {symbol}")

    con.close()

    if extracted:
        push_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)
    else:
        logger.info("Nothing new — warehouse file not re-uploaded.")
```

- [ ] **Step 5: Update the one test that manipulated the old dedup mechanism directly**

In `tests/extract/test_extract_financials.py`, replace:

```python
import json

import duckdb

from src.extract.extract_financials import (
    already_extracted,
    ensure_tables,
    extract_financials,
    list_financials_symbols,
)


def test_list_financials_symbols_lists_json_files(s3_client):
    s3_client.put_object(Bucket="cse-scraped", Key="tv_financials/IAM.json", Body=b"{}")
    s3_client.put_object(Bucket="cse-scraped", Key="tv_financials/ATW.json", Body=b"{}")
    s3_client.put_object(Bucket="cse-scraped", Key="tv_financials/notes.txt", Body=b"x")

    symbols = list_financials_symbols(s3_client)
    assert symbols == ["ATW", "IAM"]


def test_already_extracted_tracks_symbols():
    con = duckdb.connect(":memory:")
    ensure_tables(con)
    assert already_extracted(con, "IAM") is False

    con.execute(
        "INSERT INTO fact_financials_statements VALUES (?, ?, ?, ?)",
        ["IAM", "2023", "total_revenue", 1200.0],
    )
    assert already_extracted(con, "IAM") is True
    con.close()
```

with:

```python
import json

import duckdb

from src.extract.extract_financials import (
    INGESTED_FINANCIALS_TABLE,
    already_extracted,
    ensure_tables,
    extract_financials,
    list_financials_symbols,
)
from src.storage.warehouse import mark_ingested


def test_list_financials_symbols_lists_json_files(s3_client):
    s3_client.put_object(Bucket="cse-scraped", Key="tv_financials/IAM.json", Body=b"{}")
    s3_client.put_object(Bucket="cse-scraped", Key="tv_financials/ATW.json", Body=b"{}")
    s3_client.put_object(Bucket="cse-scraped", Key="tv_financials/notes.txt", Body=b"x")

    symbols = list_financials_symbols(s3_client)
    assert symbols == ["ATW", "IAM"]


def test_already_extracted_tracks_symbols():
    con = duckdb.connect(":memory:")
    ensure_tables(con)
    assert already_extracted(con, "IAM") is False

    mark_ingested(con, INGESTED_FINANCIALS_TABLE, "IAM")
    assert already_extracted(con, "IAM") is True
    con.close()
```

(The rest of `tests/extract/test_extract_financials.py` — `test_extract_financials_parses_statements_and_dividends`, `test_extract_financials_returns_false_when_no_matching_block`, `test_extract_financials_is_idempotent_via_already_extracted` — is unchanged: they exercise `extract_financials()`/`already_extracted()` through their public behavior, which is preserved.)

- [ ] **Step 6: Run tests to verify they pass**

Run: `uv run pytest tests/extract/test_extract_financials.py -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/extract/extract_financials.py tests/extract/test_extract_financials.py
git commit -m "refactor: standardize logging, constants, and ingestion tracking in extract_financials.py"
```

---

## Task 5: `src/scrape/scrape_cse.py` — logging + PDF key lambda

**Files:**
- Modify: `src/scrape/scrape_cse.py`
- Test: `tests/scrape/test_scrape_cse.py` (no changes expected)

- [ ] **Step 1: Update imports and add the key lambda constant**

Replace:

```python
import time
from datetime import date, timedelta

import requests
import urllib3
from dateutil.relativedelta import relativedelta

from src.constants import BUCKET_SCRAPED, HEADERS_CSE
from src.storage.client import get_client, object_exists

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
```

with:

```python
import logging
import time
from datetime import date, timedelta

import requests
import urllib3
from dateutil.relativedelta import relativedelta

from src.constants import BUCKET_SCRAPED, HEADERS_CSE
from src.logging_config import setup_logging
from src.storage.client import get_client, object_exists

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

DAILY_BULLETIN_KEY = lambda date_str: f"daily_bulletins/{date_str}_daily_report.pdf"

logger = logging.getLogger(__name__)
```

- [ ] **Step 2: Convert `download_file` to logging**

Replace:

```python
def download_file(url: str, key: str, session: requests.Session, client) -> bool:
    try:
        resp = session.get(
            url, headers=HEADERS_CSE, verify=False, timeout=10, stream=False
        )
        content_type = resp.headers.get("Content-Type", "")
        if "application/json" in content_type or resp.content.strip().startswith(b"{"):
            print(f"Doesn't exist: {key}")
            return False
        resp.raise_for_status()

        client.put_object(
            Bucket=BUCKET_SCRAPED,
            Key=key,
            Body=resp.content,
            ContentType="application/pdf",
        )

        size_kb = len(resp.content) / 1024
        print(f"{key}  ({size_kb:.0f} KB)")

    except requests.HTTPError as e:
        print(f"HTTP error for {key}: {e}")

    except Exception as e:
        print(f"Failed {key}: {e}")
```

with:

```python
def download_file(url: str, key: str, session: requests.Session, client) -> bool:
    try:
        resp = session.get(
            url, headers=HEADERS_CSE, verify=False, timeout=10, stream=False
        )
        content_type = resp.headers.get("Content-Type", "")
        if "application/json" in content_type or resp.content.strip().startswith(b"{"):
            logger.debug(f"Doesn't exist: {key}")
            return False
        resp.raise_for_status()

        client.put_object(
            Bucket=BUCKET_SCRAPED,
            Key=key,
            Body=resp.content,
            ContentType="application/pdf",
        )

        size_kb = len(resp.content) / 1024
        logger.info(f"{key}  ({size_kb:.0f} KB)")

    except requests.HTTPError:
        logger.exception(f"HTTP error for {key}")

    except Exception:
        logger.exception(f"Failed {key}")
```

- [ ] **Step 3: Convert `scrape_daily` to logging and use the key lambda**

Replace:

```python
def scrape_daily(start_date: date, client, session: requests.Session) -> None:
    today = date.today()
    current = start_date

    print(f"Scraping daily reports from {start_date} to {today}...")

    while current <= today:
        if current.weekday() >= 5:
            current += timedelta(days=1)
            continue

        date_str = current.strftime("%Y-%m-%d")
        key = f"daily_bulletins/{date_str}_daily_report.pdf"

        if object_exists(client, BUCKET_SCRAPED, key):
            print(f"Already exists: {key}")
            current += timedelta(days=1)
            continue
```

with:

```python
def scrape_daily(start_date: date, client, session: requests.Session) -> None:
    today = date.today()
    current = start_date

    logger.info(f"Scraping daily reports from {start_date} to {today}...")

    while current <= today:
        if current.weekday() >= 5:
            current += timedelta(days=1)
            continue

        date_str = current.strftime("%Y-%m-%d")
        key = DAILY_BULLETIN_KEY(date_str)

        if object_exists(client, BUCKET_SCRAPED, key):
            logger.debug(f"Already exists: {key}")
            current += timedelta(days=1)
            continue
```

- [ ] **Step 4: Add `setup_logging` to `main()`**

Replace:

```python
def main():
    client = get_client()
    session = requests.Session()
```

with:

```python
def main():
    setup_logging("scrape_cse")
    client = get_client()
    session = requests.Session()
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/scrape/test_scrape_cse.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/scrape/scrape_cse.py
git commit -m "refactor: standardize logging and key constant in scrape_cse.py"
```

---

## Task 6: `src/scrape/scrape_financials.py` — logging + JSON key lambda

**Files:**
- Modify: `src/scrape/scrape_financials.py`
- Test: `tests/scrape/test_scrape_financials.py` (no changes expected)

- [ ] **Step 1: Update imports and add the key lambda constant**

Replace:

```python
import io
import json
import time

import pandas as pd
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

from src.constants import BUCKET_READY, BUCKET_SCRAPED, WEBSOCKET_INTERCEPT
from src.storage.client import get_client
```

with:

```python
import io
import json
import logging
import time

import pandas as pd
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

from src.constants import BUCKET_READY, BUCKET_SCRAPED, WEBSOCKET_INTERCEPT
from src.logging_config import setup_logging
from src.storage.client import get_client

TV_FINANCIALS_KEY = lambda symbol: f"tv_financials/{symbol.split('-')[-1]}.json"

logger = logging.getLogger(__name__)
```

- [ ] **Step 2: Convert `get_financials` to logging and use the key lambda**

Replace:

```python
def get_financials(client, driver, symbol: str) -> list:
    key = f"tv_financials/{symbol.split('-')[-1]}.json"

    url = f"https://www.tradingview.com/symbols/{symbol}"
    print(f"-> Loading: {url}")

    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {"source": WEBSOCKET_INTERCEPT},
    )

    driver.get(url)
    print("Waiting 20s for WebSocket data...")
    time.sleep(20)

    messages = driver.execute_script("return window.__wsMessages || [];")

    body = json.dumps(
        {"financial_data": messages}, indent=2, ensure_ascii=False
    ).encode("utf-8")
    client.put_object(
        Bucket=BUCKET_SCRAPED, Key=key, Body=body, ContentType="application/json"
    )
    print(f"Uploaded -> {BUCKET_SCRAPED}/{key}")
    return messages
```

with:

```python
def get_financials(client, driver, symbol: str) -> list:
    key = TV_FINANCIALS_KEY(symbol)

    url = f"https://www.tradingview.com/symbols/{symbol}"
    logger.info(f"-> Loading: {url}")

    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {"source": WEBSOCKET_INTERCEPT},
    )

    driver.get(url)
    logger.debug("Waiting 20s for WebSocket data...")
    time.sleep(20)

    messages = driver.execute_script("return window.__wsMessages || [];")

    body = json.dumps(
        {"financial_data": messages}, indent=2, ensure_ascii=False
    ).encode("utf-8")
    client.put_object(
        Bucket=BUCKET_SCRAPED, Key=key, Body=body, ContentType="application/json"
    )
    logger.info(f"Uploaded -> {BUCKET_SCRAPED}/{key}")
    return messages
```

- [ ] **Step 3: Convert `main()` to logging**

Replace:

```python
def main():
    client = get_client()
    symbols = get_symbols(client)

    driver = None
    for attempt in range(3):
        try:
            driver = setup_driver()
            break
        except WebDriverException as exc:
            print(f"ERROR launching Chrome, attempt {attempt + 1}/3: {exc}")
            time.sleep(3)
    if driver is None:
        print("Could not launch Chrome after 3 attempts, giving up.")
        return

    try:
        for symbol in symbols:
            print(f"\n{'═' * 50}")
            print(f"Symbol: {symbol}")
            print(f"{'═' * 50}")

            messages = get_financials(client, driver, symbol)
            if not messages:
                print("No financials captured")
            time.sleep(3)
    finally:
        driver.quit()
```

with:

```python
def main():
    setup_logging("scrape_financials")
    client = get_client()
    symbols = get_symbols(client)

    driver = None
    for attempt in range(3):
        try:
            driver = setup_driver()
            break
        except WebDriverException:
            logger.exception(f"ERROR launching Chrome, attempt {attempt + 1}/3")
            time.sleep(3)
    if driver is None:
        logger.error("Could not launch Chrome after 3 attempts, giving up.")
        return

    try:
        for symbol in symbols:
            logger.info(f"Symbol: {symbol}")

            messages = get_financials(client, driver, symbol)
            if not messages:
                logger.warning("No financials captured")
            time.sleep(3)
    finally:
        driver.quit()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/scrape/test_scrape_financials.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/scrape/scrape_financials.py
git commit -m "refactor: standardize logging and key constant in scrape_financials.py"
```

---

## Task 7: `src/scrape/scrape_tv.py` — logging only

**Files:**
- Modify: `src/scrape/scrape_tv.py`
- Test: `tests/scrape/test_scrape_tv.py` (no changes expected)

- [ ] **Step 1: Update imports**

Replace:

```python
import io
import time

import duckdb
import pandas as pd
from botocore.exceptions import ClientError
from tvDatafeed import Interval, TvDatafeed

from src.constants import BUCKET_READY, ROOT_PATH
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

WAREHOUSE_NAME = "tv_ohlcv"
TYPE_INFO = {
    "stocks": "fact_stock_ohlcv",
    "indices": "fact_index_ohlcv",
}
```

with:

```python
import io
import logging
import time

import duckdb
import pandas as pd
from botocore.exceptions import ClientError
from tvDatafeed import Interval, TvDatafeed

from src.constants import BUCKET_READY, ROOT_PATH
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

WAREHOUSE_NAME = "tv_ohlcv"
TYPE_INFO = {
    "stocks": "fact_stock_ohlcv",
    "indices": "fact_index_ohlcv",
}

logger = logging.getLogger(__name__)
```

- [ ] **Step 2: Convert `tv_get_hist` to logging**

Replace:

```python
        except Exception as e:
            print(
                f"tv.get_hist() exception for symbol={symbol}, exchange={exchange},"
                f" attempt {attempt + 1}/{max_retries}: {e}\nRetrying in {wait_seconds} seconds..."
            )
            time.sleep(wait_seconds)
            continue

        print(
            f"tv.get_hist() returned None for symbol={symbol} exchange={exchange}, "
            f"attempt {attempt + 1}/{max_retries}. Retrying in {wait_seconds} seconds..."
        )
        time.sleep(wait_seconds)
    print(
        f"tv.get_hist() repeatedly failed for symbol={symbol}, exchange={exchange}. Giving up."
    )
    return None
```

with:

```python
        except Exception:
            logger.exception(
                f"tv.get_hist() exception for symbol={symbol}, exchange={exchange}, "
                f"attempt {attempt + 1}/{max_retries}. Retrying in {wait_seconds} seconds..."
            )
            time.sleep(wait_seconds)
            continue

        logger.warning(
            f"tv.get_hist() returned None for symbol={symbol} exchange={exchange}, "
            f"attempt {attempt + 1}/{max_retries}. Retrying in {wait_seconds} seconds..."
        )
        time.sleep(wait_seconds)
    logger.warning(
        f"tv.get_hist() repeatedly failed for symbol={symbol}, exchange={exchange}. Giving up."
    )
    return None
```

- [ ] **Step 3: Convert `fetch_symbol` to logging**

Replace:

```python
    if df is None or df.empty:
        print(f"Failed to retrieve data for {symbol} after several retries. Skipping.")
        return False
```

with:

```python
    if df is None or df.empty:
        logger.warning(f"Failed to retrieve data for {symbol} after several retries. Skipping.")
        return False
```

- [ ] **Step 4: Convert `main()` to logging**

Replace:

```python
    client = get_client()
    df_info = load_info_csv(client)
```

with:

```python
    setup_logging("scrape_tv")
    client = get_client()
    df_info = load_info_csv(client)
```

Replace:

```python
        print(asset)
        wrote = fetch_symbol(
```

with:

```python
        logger.info(f"Fetching {asset}")
        wrote = fetch_symbol(
```

Replace:

```python
    if changed:
        push_warehouse(client, WAREHOUSE_NAME, BUCKET_READY)
    else:
        print("Nothing new — warehouse file not re-uploaded.")
```

with:

```python
    if changed:
        push_warehouse(client, WAREHOUSE_NAME, BUCKET_READY)
    else:
        logger.info("Nothing new — warehouse file not re-uploaded.")
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/scrape/test_scrape_tv.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/scrape/scrape_tv.py
git commit -m "refactor: standardize logging in scrape_tv.py"
```

---

## Task 8: `src/scrape/scrape_boursenews.py` — logging + constants + ingestion wiring

**Files:**
- Modify: `src/scrape/scrape_boursenews.py`
- Test: `tests/scrape/test_scrape_boursenews.py` (no changes expected — `run()` signature and behavior preserved)

**Interfaces:**
- Consumes: `ensure_ingested_table`, `mark_ingested` from `src/storage/warehouse.py`.

- [ ] **Step 1: Update imports and add constants**

Replace:

```python
import re
import time

import duckdb
import pandas as pd
import requests
from bs4 import BeautifulSoup

from src.constants import BUCKET_SCRAPED, HEADERS_BOURSE_NEWS, ROOT_PATH
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

NEWS_WAREHOUSE_NAME = "boursenews"
NEWS_KEY = "news/boursenews.duckdb"
```

with:

```python
import logging
import re
import time

import duckdb
import pandas as pd
import requests
from bs4 import BeautifulSoup

from src.constants import BUCKET_SCRAPED, HEADERS_BOURSE_NEWS, ROOT_PATH
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import (
    ensure_ingested_table,
    mark_ingested,
    pull_warehouse,
    push_warehouse,
)

NEWS_WAREHOUSE_NAME = "boursenews"
NEWS_KEY = "news/boursenews.duckdb"
ARTICLES_TABLE = "articles"
INGESTED_ARTICLES_TABLE = "_ingested_articles"
```

Add, right after the `ARTICLE_COLUMNS` list:

```python
logger = logging.getLogger(__name__)
```

- [ ] **Step 2: Parametrize the `articles` table name and add the ingestion table**

Replace:

```python
def ensure_articles_table(con) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS articles (
            url VARCHAR PRIMARY KEY,
            category VARCHAR,
            title VARCHAR,
            date VARCHAR,
            lead VARCHAR,
            body VARCHAR,
            image_url VARCHAR,
            tags VARCHAR[],
            title_listing VARCHAR,
            date_listing VARCHAR,
            author_listing VARCHAR,
            excerpt_listing VARCHAR,
            error VARCHAR
        )
    """)


def existing_urls(con) -> set[str]:
    rows = con.execute("SELECT url FROM articles").fetchall()
    return {normalize_url(r[0]) for r in rows}
```

with:

```python
def ensure_articles_table(con) -> None:
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {ARTICLES_TABLE} (
            url VARCHAR PRIMARY KEY,
            category VARCHAR,
            title VARCHAR,
            date VARCHAR,
            lead VARCHAR,
            body VARCHAR,
            image_url VARCHAR,
            tags VARCHAR[],
            title_listing VARCHAR,
            date_listing VARCHAR,
            author_listing VARCHAR,
            excerpt_listing VARCHAR,
            error VARCHAR
        )
    """)
    ensure_ingested_table(con, INGESTED_ARTICLES_TABLE)


def existing_urls(con) -> set[str]:
    rows = con.execute(f"SELECT url FROM {ARTICLES_TABLE}").fetchall()
    return {normalize_url(r[0]) for r in rows}
```

- [ ] **Step 3: Parametrize `insert_articles`**

Replace:

```python
def insert_articles(con, articles: list[dict]) -> int:
    if not articles:
        return 0
    rows = [normalize_article_record(a) for a in articles]
    df = pd.DataFrame(rows, columns=ARTICLE_COLUMNS)  # noqa: F841 (referenced by name in the SQL string below)
    before = con.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    con.execute("INSERT INTO articles SELECT * FROM df ON CONFLICT (url) DO NOTHING")
    after = con.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    return after - before
```

with:

```python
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
```

- [ ] **Step 4: Convert `fetch_listing_candidates` to logging**

Replace:

```python
    for idx, page_num in enumerate(range(start_page, hi), start=1):
        if max_new is not None and len(candidates) >= max_new:
            break

        url = f"https://boursenews.ma/articles/marches/{page_num}"
        print(f"[listing {idx}] page {page_num} … ", end="", flush=True)
        try:
            r = session.get(url, headers=HEADERS_BOURSE_NEWS, timeout=15)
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
```

with:

```python
    for idx, page_num in enumerate(range(start_page, hi), start=1):
        if max_new is not None and len(candidates) >= max_new:
            break

        url = f"https://boursenews.ma/articles/marches/{page_num}"
        try:
            r = session.get(url, headers=HEADERS_BOURSE_NEWS, timeout=15)
            r.encoding = "utf-8"
            r.raise_for_status()
        except requests.RequestException:
            logger.exception(f"[listing {idx}] page {page_num} failed")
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

        logger.debug(
            f"[listing {idx}] page {page_num}: {len(rows)} rows, "
            f"+{new_on_page} new (queue: {len(candidates)})"
        )

        if page_num < hi - 1:
            time.sleep(delay)

    return candidates
```

- [ ] **Step 5: Convert `scrape_full_for_listings` to logging**

Replace:

```python
    for i, row in enumerate(listings, start=1):
        url = row["url"]
        print(f"[article {i}/{total}] {url} … ", end="", flush=True)
        try:
            r = session.get(url, headers=HEADERS_BOURSE_NEWS, timeout=15)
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
```

with:

```python
    for i, row in enumerate(listings, start=1):
        url = row["url"]
        try:
            r = session.get(url, headers=HEADERS_BOURSE_NEWS, timeout=15)
            r.encoding = "utf-8"
            r.raise_for_status()
        except requests.RequestException as exc:
            logger.exception(f"[article {i}/{total}] {url} failed")
            err = merge_listing_into_article({"url": url, "error": str(exc)}, row)
            results.append(err)
            if i < total:
                time.sleep(delay)
            continue

        article = parse_article(r.text, url)
        merged = merge_listing_into_article(article, row)
        results.append(merged)
        preview = article["title"][:60] if article.get("title") else "(no title)"
        logger.debug(f"[article {i}/{total}] {url}: OK [{preview}]")

        if i < total:
            time.sleep(delay)

    return results
```

- [ ] **Step 6: Convert `run()` to logging and wire in `mark_ingested`**

Replace:

```python
    pull_warehouse(client, NEWS_WAREHOUSE_NAME, BUCKET_SCRAPED, key=NEWS_KEY)
    con = duckdb.connect(
        str(ROOT_PATH / "data" / "warehouse" / f"{NEWS_WAREHOUSE_NAME}.duckdb")
    )
    ensure_articles_table(con)

    have = existing_urls(con)
    session = requests.Session()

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
        con.close()
        return

    print(f"\nFetching full text for {len(listings)} new article(s) …\n")
    fetched = scrape_full_for_listings(session, listings, delay=article_delay)
    inserted = insert_articles(con, fetched)
    con.close()

    push_warehouse(client, NEWS_WAREHOUSE_NAME, BUCKET_SCRAPED, key=NEWS_KEY)
    print(f"\nInserted {inserted} new article(s) -> {BUCKET_SCRAPED}/{NEWS_KEY}")
```

with:

```python
    pull_warehouse(client, NEWS_WAREHOUSE_NAME, BUCKET_SCRAPED, key=NEWS_KEY)
    con = duckdb.connect(
        str(ROOT_PATH / "data" / "warehouse" / f"{NEWS_WAREHOUSE_NAME}.duckdb")
    )
    ensure_articles_table(con)

    have = existing_urls(con)
    session = requests.Session()

    logger.info(f"{len(have)} article(s) already ingested.")

    last_page = end_page
    if scrape_all_pages or last_page is None:
        logger.info("Detecting pagination …")
        last_page = get_total_pages(session)
        logger.info(f"Last listing page: {last_page}")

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
        logger.info("No new articles to fetch (all URLs on listing run were already saved).")
        con.close()
        return

    logger.info(f"Fetching full text for {len(listings)} new article(s) …")
    fetched = scrape_full_for_listings(session, listings, delay=article_delay)
    inserted = insert_articles(con, fetched)
    for row in fetched:
        mark_ingested(con, INGESTED_ARTICLES_TABLE, normalize_url(row["url"]))
    con.close()

    push_warehouse(client, NEWS_WAREHOUSE_NAME, BUCKET_SCRAPED, key=NEWS_KEY)
    logger.info(
        f"Inserted {inserted} new article(s), marked {len(fetched)} as ingested "
        f"-> {BUCKET_SCRAPED}/{NEWS_KEY}"
    )
```

- [ ] **Step 7: Add `setup_logging` to `main()`**

Replace:

```python
def main() -> None:
    SCRAPE_ALL = False
```

with:

```python
def main() -> None:
    setup_logging("scrape_boursenews")
    SCRAPE_ALL = False
```

- [ ] **Step 8: Run tests to verify they pass**

Run: `uv run pytest tests/scrape/test_scrape_boursenews.py -v`
Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add src/scrape/scrape_boursenews.py
git commit -m "refactor: standardize logging, constants, and ingestion tracking in scrape_boursenews.py"
```

---

## Task 9: `src/scrape/scrape_leboursier.py` — logging + constants + ingestion wiring

**Files:**
- Modify: `src/scrape/scrape_leboursier.py`
- Test: `tests/scrape/test_scrape_leboursier.py` (no changes expected)

**Interfaces:**
- Consumes: `ensure_ingested_table`, `mark_ingested` from `src/storage/warehouse.py`.

- [ ] **Step 1: Update imports and add constants**

Replace:

```python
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
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

LEBOURSIER_WAREHOUSE_NAME = "leboursier"
LEBOURSIER_KEY = "news/leboursier.duckdb"
```

with:

```python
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
```

Add, right after the module-level constants (`PAGE_LOAD_WAIT` etc.):

```python
logger = logging.getLogger(__name__)
```

- [ ] **Step 2: Parametrize `ensure_articles_table` / `existing_urls` / `insert_articles`**

Replace:

```python
def ensure_articles_table(con) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS articles (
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


def existing_urls(con) -> set[str]:
    rows = con.execute("SELECT url FROM articles").fetchall()
    return {normalize_url(r[0]) for r in rows}
```

with:

```python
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
```

Replace:

```python
def insert_articles(con, articles: list[dict]) -> int:
    if not articles:
        return 0
    rows = [normalize_article_record(a) for a in articles]
    df = pd.DataFrame(rows, columns=ARTICLE_COLUMNS)  # noqa: F841 (referenced by name in the SQL string below)
    before = con.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    con.execute("INSERT INTO articles SELECT * FROM df ON CONFLICT (url) DO NOTHING")
    after = con.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
    return after - before
```

with:

```python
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
```

- [ ] **Step 3: Convert `setup_driver`/`_load_listing_html` to logging**

Replace:

```python
    driver = None
    for attempt in range(3):
        try:
            driver = setup_driver()
            break
        except WebDriverException as exc:
            print(f"ERROR launching Chrome for {url}, attempt {attempt + 1}/3: {exc}")
            time.sleep(3)
    if driver is None:
        return None
    try:
        driver.get(url)
        time.sleep(PAGE_LOAD_WAIT)
        return driver.page_source
    except WebDriverException as exc:
        print(f"ERROR loading {url}: {exc}")
        return None
    finally:
        driver.quit()
```

with:

```python
    driver = None
    for attempt in range(3):
        try:
            driver = setup_driver()
            break
        except WebDriverException:
            logger.exception(f"ERROR launching Chrome for {url}, attempt {attempt + 1}/3")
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
```

- [ ] **Step 4: Convert `fetch_listing_candidates` to logging**

Replace:

```python
    for idx, page_num in enumerate(range(start_page, hi), start=1):
        if max_new is not None and len(candidates) >= max_new:
            break

        print(f"[listing {idx}] page {page_num} … ", end="", flush=True)
        html = _load_listing_html(page_num)
        if html is None:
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

        print(f"{len(rows)} rows, +{new_on_page} new (queue: {len(candidates)})")

        if page_num < hi - 1:
            time.sleep(delay)

    return candidates
```

with:

```python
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
```

- [ ] **Step 5: Convert `fetch_full_for_listings` to logging**

Replace:

```python
    for i, row in enumerate(listings, start=1):
        url = row["url"]
        post_id = extract_post_id(url)
        print(f"[article {i}/{total}] {url} … ", end="", flush=True)

        if post_id is None:
            print("ERROR: could not extract post id from URL")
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
            print(f"ERROR: {exc}")
            err = merge_listing_into_article({"url": url, "error": str(exc)}, row)
            results.append(err)
            if i < total:
                time.sleep(delay)
            continue

        article = parse_article(data)
        merged = merge_listing_into_article(article, row)
        results.append(merged)
        preview = article["title"][:60] if article.get("title") else "(no title)"
        print(f"OK [{preview}]")

        if i < total:
            time.sleep(delay)

    return results
```

with:

```python
    for i, row in enumerate(listings, start=1):
        url = row["url"]
        post_id = extract_post_id(url)

        if post_id is None:
            logger.warning(f"[article {i}/{total}] {url}: could not extract post id from URL")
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
```

- [ ] **Step 6: Convert `run()` to logging and wire in `mark_ingested`**

Replace:

```python
    pull_warehouse(
        client, LEBOURSIER_WAREHOUSE_NAME, BUCKET_SCRAPED, key=LEBOURSIER_KEY
    )
    con = duckdb.connect(
        str(ROOT_PATH / "data" / "warehouse" / f"{LEBOURSIER_WAREHOUSE_NAME}.duckdb")
    )
    ensure_articles_table(con)

    have = existing_urls(con)
    print(f"Already stored (by URL): {len(have)}")

    last_page = end_page
    if scrape_all_pages or last_page is None:
        print("Detecting pagination …")
        last_page = get_total_pages()
        print(f"Last listing page: {last_page}")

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
        print("No new articles to fetch (all URLs on listing run were already saved).")
        con.close()
        return

    print(f"\nFetching full text for {len(listings)} new article(s) …\n")
    session = requests.Session()
    fetched = fetch_full_for_listings(session, listings, delay=article_delay)
    inserted = insert_articles(con, fetched)
    con.close()

    push_warehouse(
        client, LEBOURSIER_WAREHOUSE_NAME, BUCKET_SCRAPED, key=LEBOURSIER_KEY
    )
    print(f"\nInserted {inserted} new article(s) -> {BUCKET_SCRAPED}/{LEBOURSIER_KEY}")
```

with:

```python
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
        logger.info("No new articles to fetch (all URLs on listing run were already saved).")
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
```

- [ ] **Step 7: Add `setup_logging` to `main()`**

Replace:

```python
def main() -> None:
    SCRAPE_ALL = False
```

with:

```python
def main() -> None:
    setup_logging("scrape_leboursier")
    SCRAPE_ALL = False
```

- [ ] **Step 8: Run tests to verify they pass**

Run: `uv run pytest tests/scrape/test_scrape_leboursier.py -v`
Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add src/scrape/scrape_leboursier.py
git commit -m "refactor: standardize logging, constants, and ingestion tracking in scrape_leboursier.py"
```

---

## Task 10: `src/transform/process_daily.py` — logging + constants

**Files:**
- Modify: `src/transform/process_daily.py`
- Test: `tests/transform/test_process_daily.py` (no changes expected)

- [ ] **Step 1: Update imports and add constants**

Replace:

```python
import io

import duckdb
import pandas as pd
from botocore.exceptions import ClientError

from src.constants import BUCKET_EXTRACTED, BUCKET_READY, ROOT_PATH
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

PRICES_WAREHOUSE_NAME = "cse_prices"
```

with:

```python
import io
import logging

import duckdb
import pandas as pd
from botocore.exceptions import ClientError

from src.constants import BUCKET_EXTRACTED, BUCKET_READY, ROOT_PATH
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

DAILY_BULLETINS_WAREHOUSE_NAME = "daily_bulletins"
PRICES_WAREHOUSE_NAME = "cse_prices"
FACT_ASSET_OHLC = "fact_asset_ohlc"
FACT_ASSET_TRANSACTIONS = "fact_asset_transactions"
FACT_INDEX_CLOSE = "fact_index_close"
FACT_OHLCV = "fact_ohlcv"

logger = logging.getLogger(__name__)
```

- [ ] **Step 2: Use the constants in `__init__` and `get_tables`**

Replace:

```python
    def __init__(self) -> None:
        client = get_client()
        self.df_info = self._load_info_csv(client)

        db_name = "daily_bulletins"
        pull_warehouse(client, db_name, BUCKET_EXTRACTED)
        con = duckdb.connect(
            str(ROOT_PATH / "data" / "warehouse" / f"{db_name}.duckdb"), read_only=True
        )
        try:
            self.df_prices = self.get_tables(con, "asset_ohlc")
            self.df_transactions = self.get_tables(con, "asset_transactions")
            self.df_index = self.get_tables(con, "index_close")
        finally:
            con.close()
```

with:

```python
    def __init__(self) -> None:
        client = get_client()
        self.df_info = self._load_info_csv(client)

        pull_warehouse(client, DAILY_BULLETINS_WAREHOUSE_NAME, BUCKET_EXTRACTED)
        con = duckdb.connect(
            str(ROOT_PATH / "data" / "warehouse" / f"{DAILY_BULLETINS_WAREHOUSE_NAME}.duckdb"),
            read_only=True,
        )
        try:
            self.df_prices = self.get_tables(con, FACT_ASSET_OHLC)
            self.df_transactions = self.get_tables(con, FACT_ASSET_TRANSACTIONS)
            self.df_index = self.get_tables(con, FACT_INDEX_CLOSE)
        finally:
            con.close()
```

Replace:

```python
    def get_tables(self, con, name: str) -> pd.DataFrame:
        return con.execute(f"SELECT * FROM fact_{name}").df()
```

with:

```python
    def get_tables(self, con, table: str) -> pd.DataFrame:
        return con.execute(f"SELECT * FROM {table}").df()
```

- [ ] **Step 3: Use the constant in `save_ohlcv`**

Replace:

```python
        try:
            con.execute("CREATE OR REPLACE TABLE fact_ohlcv AS SELECT * FROM df")
        finally:
            con.close()
```

with:

```python
        try:
            con.execute(f"CREATE OR REPLACE TABLE {FACT_OHLCV} AS SELECT * FROM df")
        finally:
            con.close()
```

- [ ] **Step 4: Add `setup_logging` to `main()`**

Replace:

```python
def main() -> None:
    processor = ProcessPrices()
    df = processor.get_ohlcv()
    processor.save_ohlcv(df)
```

with:

```python
def main() -> None:
    setup_logging("process_daily")
    processor = ProcessPrices()
    df = processor.get_ohlcv()
    processor.save_ohlcv(df)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/transform/test_process_daily.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/transform/process_daily.py
git commit -m "refactor: standardize logging and constants in process_daily.py"
```

---

## Task 11: `src/transform/process_financials.py` — logging + constants

**Files:**
- Modify: `src/transform/process_financials.py`
- Test: `tests/transform/test_process_financials.py` (no changes expected)

- [ ] **Step 1: Update imports and add constants**

Replace:

```python
import duckdb
import numpy as np
import pandas as pd

from src.constants import (
    BALANCE_SHEET_COLUMNS,
    BUCKET_EXTRACTED,
    BUCKET_READY,
    CASH_FLOW_COLUMNS,
    INCOME_STATEMENT_COLUMNS,
    ROOT_PATH,
    SYMBOLS_INDUSTRY,
)
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse
```

with:

```python
import logging

import duckdb
import numpy as np
import pandas as pd

from src.constants import (
    BALANCE_SHEET_COLUMNS,
    BUCKET_EXTRACTED,
    BUCKET_READY,
    CASH_FLOW_COLUMNS,
    INCOME_STATEMENT_COLUMNS,
    ROOT_PATH,
    SYMBOLS_INDUSTRY,
)
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

TV_FINANCIALS_WAREHOUSE_NAME = "tv_financials"
PRICES_WAREHOUSE_NAME = "cse_prices"
FUNDAMENTALS_WAREHOUSE_NAME = "fundamentals"
FACT_FINANCIALS_STATEMENTS = "fact_financials_statements"
FACT_FINANCIALS_DIVIDENDS = "fact_financials_dividends"
FACT_OHLCV = "fact_ohlcv"
FACT_INCOME_STATEMENT = "fact_income_statement"
FACT_INCOME_STATEMENT_TOTAL_REVENUE = "fact_income_statement_total_revenue"
FACT_INCOME_STATEMENT_OPER_INCOME = "fact_income_statement_oper_income"
FACT_INCOME_STATEMENT_NET_INCOME = "fact_income_statement_net_income"
FACT_BALANCE_SHEET = "fact_balance_sheet"
FACT_BALANCE_SHEET_TOTAL_ASSETS = "fact_balance_sheet_total_assets"
FACT_BALANCE_SHEET_TOTAL_LIABILITIES = "fact_balance_sheet_total_liabilities"
FACT_BALANCE_SHEET_TOTAL_EQUITY = "fact_balance_sheet_total_equity"
FACT_CASH_FLOW_STATEMENT = "fact_cash_flow_statement"
FACT_CASH_FLOW_STATEMENT_CASH_OPERATING = "fact_cash_flow_statement_cash_operating"
FACT_CASH_FLOW_STATEMENT_CASH_INVESTING = "fact_cash_flow_statement_cash_investing"
FACT_CASH_FLOW_STATEMENT_CASH_FINANCING = "fact_cash_flow_statement_cash_financing"
FACT_KPIS = "fact_kpis"

logger = logging.getLogger(__name__)
```

- [ ] **Step 2: Use the constants in `__init__`, `get_financials`, `get_dividends`, `get_prices`**

Replace:

```python
    def __init__(self) -> None:
        WAREHOUSE_NAME = "tv_financials"
        client = get_client()
        pull_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)
        con = duckdb.connect(
            str(ROOT_PATH / "data" / "warehouse" / f"{WAREHOUSE_NAME}.duckdb"),
            read_only=True,
        )
```

with:

```python
    def __init__(self) -> None:
        client = get_client()
        pull_warehouse(client, TV_FINANCIALS_WAREHOUSE_NAME, BUCKET_EXTRACTED)
        con = duckdb.connect(
            str(ROOT_PATH / "data" / "warehouse" / f"{TV_FINANCIALS_WAREHOUSE_NAME}.duckdb"),
            read_only=True,
        )
```

Replace:

```python
    def get_financials(self, con) -> pd.DataFrame:
        long_df = con.execute(
            "SELECT Symbol, fiscal_period, metric, value FROM fact_financials_statements"
        ).df()
        wide = long_df.pivot(
            index=["Symbol", "fiscal_period"], columns="metric", values="value"
        ).reset_index()
        wide.columns.name = None
        return wide.sort_values(["Symbol", "fiscal_period"], ignore_index=True)

    def get_dividends(self, con) -> pd.DataFrame:
        return con.execute(
            "SELECT Symbol, dividend_ex_date, dividend_payment_date, dividend_type, dividend_amount "
            "FROM fact_financials_dividends ORDER BY Symbol, dividend_ex_date"
        ).df()

    def get_prices(self) -> pd.DataFrame:
        PRICES_WAREHOUSE_NAME = "cse_prices"
        client = get_client()
        pull_warehouse(client, PRICES_WAREHOUSE_NAME, BUCKET_READY)
        con = duckdb.connect(
            str(ROOT_PATH / "data" / "warehouse" / f"{PRICES_WAREHOUSE_NAME}.duckdb"),
            read_only=True,
        )
        try:
            return con.execute(
                "SELECT * FROM fact_ohlcv WHERE Date = (SELECT MAX(Date) FROM fact_ohlcv)"
            ).df()
        finally:
            con.close()
```

with:

```python
    def get_financials(self, con) -> pd.DataFrame:
        long_df = con.execute(
            f"SELECT Symbol, fiscal_period, metric, value FROM {FACT_FINANCIALS_STATEMENTS}"
        ).df()
        wide = long_df.pivot(
            index=["Symbol", "fiscal_period"], columns="metric", values="value"
        ).reset_index()
        wide.columns.name = None
        return wide.sort_values(["Symbol", "fiscal_period"], ignore_index=True)

    def get_dividends(self, con) -> pd.DataFrame:
        return con.execute(
            "SELECT Symbol, dividend_ex_date, dividend_payment_date, dividend_type, dividend_amount "
            f"FROM {FACT_FINANCIALS_DIVIDENDS} ORDER BY Symbol, dividend_ex_date"
        ).df()

    def get_prices(self) -> pd.DataFrame:
        client = get_client()
        pull_warehouse(client, PRICES_WAREHOUSE_NAME, BUCKET_READY)
        con = duckdb.connect(
            str(ROOT_PATH / "data" / "warehouse" / f"{PRICES_WAREHOUSE_NAME}.duckdb"),
            read_only=True,
        )
        try:
            return con.execute(
                f"SELECT * FROM {FACT_OHLCV} WHERE Date = (SELECT MAX(Date) FROM {FACT_OHLCV})"
            ).df()
        finally:
            con.close()
```

- [ ] **Step 3: Use the constants in `save_fundamentals`**

Replace:

```python
    def save_fundamentals(self) -> None:
        WAREHOUSE_NAME = "fundamentals"
        tables = {
            "fact_income_statement": self.income_statement,
            "fact_income_statement_total_revenue": self.total_revenue,
            "fact_income_statement_oper_income": self.oper_income,
            "fact_income_statement_net_income": self.net_income,
            "fact_balance_sheet": self.balance_sheet,
            "fact_balance_sheet_total_assets": self.total_assets,
            "fact_balance_sheet_total_liabilities": self.total_liabilities,
            "fact_balance_sheet_total_equity": self.total_equity,
            "fact_cash_flow_statement": self.cash_flow_statement,
            "fact_cash_flow_statement_cash_operating": self.cash_operating,
            "fact_cash_flow_statement_cash_investing": self.cash_investing,
            "fact_cash_flow_statement_cash_financing": self.cash_financing,
            "fact_kpis": self.kpis,
        }

        client = get_client()
        pull_warehouse(client, WAREHOUSE_NAME, BUCKET_READY)
        con = duckdb.connect(
            str(ROOT_PATH / "data" / "warehouse" / f"{WAREHOUSE_NAME}.duckdb")
        )
        try:
            for table, df in tables.items():  # noqa: PERF102 (df referenced by name in the SQL string below)
                con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM df")
        finally:
            con.close()
        push_warehouse(client, WAREHOUSE_NAME, BUCKET_READY)
```

with:

```python
    def save_fundamentals(self) -> None:
        tables = {
            FACT_INCOME_STATEMENT: self.income_statement,
            FACT_INCOME_STATEMENT_TOTAL_REVENUE: self.total_revenue,
            FACT_INCOME_STATEMENT_OPER_INCOME: self.oper_income,
            FACT_INCOME_STATEMENT_NET_INCOME: self.net_income,
            FACT_BALANCE_SHEET: self.balance_sheet,
            FACT_BALANCE_SHEET_TOTAL_ASSETS: self.total_assets,
            FACT_BALANCE_SHEET_TOTAL_LIABILITIES: self.total_liabilities,
            FACT_BALANCE_SHEET_TOTAL_EQUITY: self.total_equity,
            FACT_CASH_FLOW_STATEMENT: self.cash_flow_statement,
            FACT_CASH_FLOW_STATEMENT_CASH_OPERATING: self.cash_operating,
            FACT_CASH_FLOW_STATEMENT_CASH_INVESTING: self.cash_investing,
            FACT_CASH_FLOW_STATEMENT_CASH_FINANCING: self.cash_financing,
            FACT_KPIS: self.kpis,
        }

        client = get_client()
        pull_warehouse(client, FUNDAMENTALS_WAREHOUSE_NAME, BUCKET_READY)
        con = duckdb.connect(
            str(ROOT_PATH / "data" / "warehouse" / f"{FUNDAMENTALS_WAREHOUSE_NAME}.duckdb")
        )
        try:
            for table, df in tables.items():  # noqa: PERF102 (df referenced by name in the SQL string below)
                con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM df")
        finally:
            con.close()
        push_warehouse(client, FUNDAMENTALS_WAREHOUSE_NAME, BUCKET_READY)
```

- [ ] **Step 4: Add `setup_logging` to `main()`**

Replace:

```python
def main() -> None:
    processor = ProcessFinancials()
    processor.save_fundamentals()
```

with:

```python
def main() -> None:
    setup_logging("process_financials")
    processor = ProcessFinancials()
    processor.save_fundamentals()
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/transform/test_process_financials.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/transform/process_financials.py
git commit -m "refactor: standardize logging and constants in process_financials.py"
```

---

## Task 12: Full verification

**Files:** none (verification only)

- [ ] **Step 1: Run the full test suite**

Run: `uv run pytest`
Expected: all tests PASS (selenium-marked tests excluded by default per `pyproject.toml`).

- [ ] **Step 2: Run ruff check**

Run: `uv run ruff check .`
Expected: no errors. In particular: no `RUF100` (unused noqa) on the `TV_FINANCIALS_KEY`/`DAILY_BULLETIN_KEY` lambda lines — they must carry no `# noqa: E731` at all, since this project's ruff config does not enable `E731` — and no `I001` on any `from src.storage.warehouse import (...)` block that mixes an aliased import (`already_ingested as warehouse_already_ingested`) with plain imports; those must be two separate `from` statements.

- [ ] **Step 3: Run ruff format**

Run: `uv run ruff format .`
Expected: no diffs beyond this change set (or auto-fixed formatting applied cleanly).

- [ ] **Step 4: Re-run the full test suite after formatting**

Run: `uv run pytest`
Expected: still all green.

- [ ] **Step 5: Commit if ruff format touched anything**

```bash
git add -A
git commit -m "style: ruff format after logging/constants standardization"
```
</content>
</invoke>
