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

TARGET_COLS = [
    "total_revenue",
    "oper_income",
    "net_income",
    "total_assets",
    "total_liabilities",
    "total_equity",
    "cash_f_operating_activities",
    "cash_f_investing_activities",
    "cash_f_financing_activities",
    "free_cash_flow",
]
DIVIDENDS_COLS = [
    "dividend_ex_date",
    "dividend_payment_date",
    "dividend_type",
    "dividend_amount",
]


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
    con.execute(f"""
        INSERT INTO {INGESTED_FINANCIALS_TABLE} (source_key)
        SELECT DISTINCT Symbol FROM {FACT_FINANCIALS_STATEMENTS}
        ON CONFLICT (source_key) DO NOTHING
    """)


def already_extracted(con, symbol: str) -> bool:
    return warehouse_already_ingested(con, INGESTED_FINANCIALS_TABLE, symbol)


def list_financials_symbols(client) -> list[str]:
    symbols: list[str] = []
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=BUCKET_SCRAPED, Prefix=TV_FINANCIALS_PREFIX):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith(".json"):
                symbols.append(key.rsplit("/", 1)[-1].removesuffix(".json"))
    return sorted(symbols)


def extract_financials(con, client, symbol: str) -> bool:
    key = TV_FINANCIALS_KEY(symbol)
    raw_bytes = client.get_object(Bucket=BUCKET_SCRAPED, Key=key)["Body"].read()
    financial_data = json.loads(raw_bytes)["financial_data"]

    financials_raw = None
    for row in financial_data:
        data = row["data"].get("p", [{}])[-1]
        if type(data) == dict:
            _keys = data.get("v", {}).keys()
            if all(col + "_fy_h" in _keys for col in TARGET_COLS):
                financials_raw = data["v"]

    if not financials_raw:
        return False

    financials = {
        k.replace("_fy_h", ""): v
        for k, v in financials_raw.items()
        if k.endswith("_fy_h")
    }
    financials = {
        k: v
        for k, v in financials.items()
        if len(v) == len(financials["fiscal_period"])
    }
    financials = pd.DataFrame(financials).sort_values("fiscal_period")

    value_cols = [c for c in financials.columns if c != "fiscal_period"]
    financials[value_cols] = financials[value_cols].apply(
        pd.to_numeric, errors="coerce"
    )

    dividends = {col: financials_raw[col + "_h"] for col in DIVIDENDS_COLS}
    dividends = pd.DataFrame(dividends)
    dividends["dividend_ex_date"] = pd.to_datetime(
        dividends["dividend_ex_date"], unit="s"
    ).dt.floor("D")
    dividends["dividend_payment_date"] = pd.to_datetime(
        dividends["dividend_payment_date"], unit="s"
    ).dt.floor("D")
    dividends = dividends.sort_values("dividend_ex_date")
    dividends.insert(0, "Symbol", symbol)

    statements = financials.melt(
        id_vars="fiscal_period", var_name="metric", value_name="value"
    )
    statements.insert(0, "Symbol", symbol)

    con.execute(f"INSERT INTO {FACT_FINANCIALS_STATEMENTS} SELECT * FROM statements")
    con.execute(f"INSERT INTO {FACT_FINANCIALS_DIVIDENDS} SELECT * FROM dividends")
    mark_ingested(con, INGESTED_FINANCIALS_TABLE, symbol)
    return True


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
                logger.warning(
                    f"{symbol}: no matching financial_data block found, skipped."
                )
        except Exception:
            logger.exception(f"Failed to extract {symbol}")

    con.close()

    if extracted:
        push_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)
    else:
        logger.info("Nothing new — warehouse file not re-uploaded.")


if __name__ == "__main__":
    main()
