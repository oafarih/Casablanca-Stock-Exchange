import json

import duckdb
import pandas as pd

from src.constants import BUCKET_EXTRACTED, BUCKET_SCRAPED, ROOT_PATH
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

WAREHOUSE_NAME = "tv_financials"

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


def list_financials_symbols(client) -> list[str]:
    symbols: list[str] = []
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=BUCKET_SCRAPED, Prefix="tv_financials/"):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith(".json"):
                symbols.append(key.rsplit("/", 1)[-1].removesuffix(".json"))
    return sorted(symbols)


def extract_financials(con, client, symbol: str) -> bool:
    key = f"tv_financials/{symbol}.json"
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

    con.execute("INSERT INTO fact_financials_statements SELECT * FROM statements")
    con.execute("INSERT INTO fact_financials_dividends SELECT * FROM dividends")
    return True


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


if __name__ == "__main__":
    main()
