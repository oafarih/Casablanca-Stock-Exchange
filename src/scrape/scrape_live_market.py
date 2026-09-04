import json
import logging
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import duckdb
import pandas as pd
import requests
import urllib3

from src.constants import BUCKET_SCRAPED, HEADERS_CSE, ROOT_PATH
from src.logging_config import setup_logging
from src.scrape.scrape_ohlcv import load_info_csv
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

CASABLANCA_TZ = ZoneInfo("Africa/Casablanca")
WAREHOUSE_NAME = "live_market"
LIVE_MARKET_KEY = "live/live_market.duckdb"
FACT_LIVE_ACTIONS = "fact_live_actions"
FACT_LIVE_TRANSACTIONS = "fact_live_transactions"
LIVE_MARKET_URL = "https://www.casablanca-bourse.com/live-market/actions/"
LIVE_TRANSACTIONS_URL = "https://www.casablanca-bourse.com/live-market/transactions"

SETTINGS_JSON_RE = re.compile(
    r'data-drupal-selector="drupal-settings-json">(.*?)</script>', re.DOTALL
)

ACTION_COLUMNS = [
    "symbol",
    "asset",
    "sector",
    "compartment",
    "status",
    "open",
    "high",
    "low",
    "close",
    "reference",
    "change_pct",
    "turnover_mad",
    "quantity",
    "nb_transactions",
    "market_cap",
    "shares_outstanding",
    "bid_price",
    "bid_quantity",
    "ask_price",
    "ask_quantity",
    "session_status",
    "scraped_at",
]

TRANSACTION_COLUMNS = [
    "symbol",
    "asset",
    "market",
    "price",
    "quantity",
    "turnover_mad",
    "trade_time",
    "scraped_at",
]

logger = logging.getLogger(__name__)


def ensure_table(con) -> None:
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {FACT_LIVE_ACTIONS} (
            symbol VARCHAR,
            asset VARCHAR,
            sector VARCHAR,
            compartment VARCHAR,
            status VARCHAR,
            open DOUBLE,
            high DOUBLE,
            low DOUBLE,
            close DOUBLE,
            reference DOUBLE,
            change_pct DOUBLE,
            turnover_mad DOUBLE,
            quantity DOUBLE,
            nb_transactions INTEGER,
            market_cap DOUBLE,
            shares_outstanding BIGINT,
            bid_price DOUBLE,
            bid_quantity DOUBLE,
            ask_price DOUBLE,
            ask_quantity DOUBLE,
            session_status VARCHAR,
            scraped_at TIMESTAMP
        )
    """)


def ensure_transactions_table(con) -> None:
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {FACT_LIVE_TRANSACTIONS} (
            symbol VARCHAR,
            asset VARCHAR,
            market VARCHAR,
            price DOUBLE,
            quantity DOUBLE,
            turnover_mad DOUBLE,
            trade_time TIMESTAMP,
            scraped_at TIMESTAMP
        )
    """)


def known_stock_symbols(df_info: pd.DataFrame) -> set[str]:
    return set(df_info.loc[df_info["type"] == "stock", "symbol"])


def filter_to_symbols(df: pd.DataFrame, symbols: set[str]) -> pd.DataFrame:
    return df[df["symbol"].isin(symbols)].reset_index(drop=True)


def parse_live_market(html: str, scraped_at: datetime) -> pd.DataFrame:
    match = SETTINGS_JSON_RE.search(html)
    if not match:
        raise ValueError("drupal-settings-json script tag not found in page")

    settings = json.loads(match.group(1))
    live_market = settings.get("live_market", {})
    actions = live_market.get("actions", [])
    session_status = live_market.get("session", {}).get("status")

    rows = []
    for a in actions:
        achat = a.get("achat") or {}
        vente = a.get("vente") or {}
        rows.append(
            {
                "symbol": a.get("symbol"),
                "asset": (a.get("emetteur") or {}).get("fr"),
                "sector": (a.get("secteur") or {}).get("fr"),
                "compartment": (a.get("compartiment") or {}).get("fr"),
                "status": (a.get("statut") or {}).get("fr"),
                "open": a.get("ouverture"),
                "high": a.get("plusHaut"),
                "low": a.get("plusBas"),
                "close": a.get("dernierCours"),
                "reference": a.get("reference"),
                "change_pct": a.get("variation"),
                "turnover_mad": a.get("volume"),
                "quantity": a.get("quantite"),
                "nb_transactions": a.get("nbTransactions"),
                "market_cap": a.get("capitalisation"),
                "shares_outstanding": a.get("nombreTitres"),
                "bid_price": achat.get("prix"),
                "bid_quantity": achat.get("quantite"),
                "ask_price": vente.get("prix"),
                "ask_quantity": vente.get("quantite"),
                "session_status": session_status,
                "scraped_at": scraped_at,
            }
        )

    return pd.DataFrame(rows, columns=ACTION_COLUMNS)


def insert_actions(con, df: pd.DataFrame) -> int:
    if df.empty:
        return 0
    con.execute(f"INSERT INTO {FACT_LIVE_ACTIONS} SELECT * FROM df")
    return len(df)


def parse_live_transactions(html: str, scraped_at: datetime) -> pd.DataFrame:
    match = SETTINGS_JSON_RE.search(html)
    if not match:
        raise ValueError("drupal-settings-json script tag not found in page")

    settings = json.loads(match.group(1))
    live_market = settings.get("live_market", {})
    transactions = live_market.get("transactions_page", {}).get("actions", [])

    rows = []
    for t in transactions:
        symbol = (t.get("symbol") or "").strip()
        rows.append(
            {
                "symbol": symbol,
                "asset": (t.get("label") or {}).get("fr"),
                "market": (t.get("market_label") or {}).get("fr"),
                "price": t.get("price"),
                "quantity": t.get("quantity"),
                "turnover_mad": t.get("volume"),
                "trade_time": pd.to_datetime(t.get("time")),
                "scraped_at": scraped_at,
            }
        )

    return pd.DataFrame(rows, columns=TRANSACTION_COLUMNS)


def upsert_transactions(con, df: pd.DataFrame) -> int:
    if df.empty:
        return 0
    for trade_date in pd.to_datetime(df["trade_time"]).dt.date.unique():
        con.execute(
            f"DELETE FROM {FACT_LIVE_TRANSACTIONS} WHERE CAST(trade_time AS DATE) = ?",
            [trade_date],
        )
    con.execute(f"INSERT INTO {FACT_LIVE_TRANSACTIONS} SELECT * FROM df")
    return len(df)


def fetch_live_market_html(session: requests.Session) -> str:
    r = session.get(LIVE_MARKET_URL, headers=HEADERS_CSE, verify=False, timeout=15)
    r.raise_for_status()
    return r.text


def fetch_live_transactions_html(session: requests.Session) -> str:
    r = session.get(
        LIVE_TRANSACTIONS_URL, headers=HEADERS_CSE, verify=False, timeout=15
    )
    r.raise_for_status()
    return r.text


def run(client) -> None:
    pull_warehouse(client, WAREHOUSE_NAME, BUCKET_SCRAPED, key=LIVE_MARKET_KEY)
    con = duckdb.connect(
        str(ROOT_PATH / "data" / "warehouse" / f"{WAREHOUSE_NAME}.duckdb")
    )
    ensure_table(con)
    ensure_transactions_table(con)

    symbols = known_stock_symbols(load_info_csv(client))
    session = requests.Session()
    scraped_at = datetime.now(CASABLANCA_TZ).replace(tzinfo=None)

    actions_df = filter_to_symbols(
        parse_live_market(fetch_live_market_html(session), scraped_at), symbols
    )
    inserted_actions = insert_actions(con, actions_df)

    transactions_df = filter_to_symbols(
        parse_live_transactions(fetch_live_transactions_html(session), scraped_at),
        symbols,
    )
    inserted_transactions = upsert_transactions(con, transactions_df)
    con.close()

    if inserted_actions or inserted_transactions:
        push_warehouse(client, WAREHOUSE_NAME, BUCKET_SCRAPED, key=LIVE_MARKET_KEY)
        logger.info(
            f"Inserted {inserted_actions} live action row(s) and "
            f"{inserted_transactions} live transaction row(s) -> "
            f"{BUCKET_SCRAPED}/{LIVE_MARKET_KEY}"
        )
    else:
        logger.info("No new rows — warehouse file not re-uploaded.")


def main() -> None:
    setup_logging("scrape_live_market")
    run(get_client())


if __name__ == "__main__":
    main()
