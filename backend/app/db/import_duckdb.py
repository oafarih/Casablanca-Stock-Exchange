import io

import duckdb
import pandas as pd
from sqlalchemy import Engine

from app.constants import BUCKET_EXTRACTED, BUCKET_READY, BUCKET_SCRAPED, ROOT_PATH
from app.db.models import (
    Asset,
    BulletinIndex,
    BulletinPrice,
    BulletinTransaction,
    Holiday,
    IngestedArticle,
    IngestedReport,
    MarketDaily,
    MarketOrder,
    NewsArticle,
)
from app.db.ops import model_columns, replace_frame
from app.db.session import get_engine
from app.log import logged
from app.storage.client import get_client, object_exists
from app.storage.warehouse import pull_warehouse

INFO_KEY = "info.csv"
REPORTS_WAREHOUSE_NAME = "reports"
MARKET_WAREHOUSE_NAME = "market"
NEWS_WAREHOUSE_NAME = "boursenews"
NEWS_KEY = "news/boursenews.duckdb"
HOLIDAYS_WAREHOUSE_NAME = "holidays"
HOLIDAYS_KEY = "holidays/holidays.duckdb"
FACT_PRICES = "fact_prices"
FACT_TRANSACTIONS = "fact_transactions"
FACT_INDEX = "fact_index"
INGESTED_REPORTS = "_ingested_reports"
FACT_MARKET = "fact_market"
FACT_ORDERS = "fact_orders"
ARTICLES_TABLE = "articles"
INGESTED_ARTICLES_TABLE = "_ingested_articles"
FACT_HOLIDAYS = "fact_holidays"

WAREHOUSES = [
    (
        REPORTS_WAREHOUSE_NAME,
        BUCKET_EXTRACTED,
        None,
        [
            (FACT_PRICES, BulletinPrice),
            (FACT_TRANSACTIONS, BulletinTransaction),
            (FACT_INDEX, BulletinIndex),
            (INGESTED_REPORTS, IngestedReport),
        ],
    ),
    (
        MARKET_WAREHOUSE_NAME,
        BUCKET_READY,
        None,
        [(FACT_MARKET, MarketDaily), (FACT_ORDERS, MarketOrder)],
    ),
    (
        NEWS_WAREHOUSE_NAME,
        BUCKET_SCRAPED,
        NEWS_KEY,
        [(ARTICLES_TABLE, NewsArticle), (INGESTED_ARTICLES_TABLE, IngestedArticle)],
    ),
    (
        HOLIDAYS_WAREHOUSE_NAME,
        BUCKET_SCRAPED,
        HOLIDAYS_KEY,
        [(FACT_HOLIDAYS, Holiday)],
    ),
]


def read_table(con, table: str, columns: list[str]) -> pd.DataFrame | None:
    rows = con.execute("SELECT table_name FROM information_schema.tables").fetchall()
    existing = {row[0] for row in rows}
    if table not in existing:
        return None
    available = [row[0] for row in con.execute(f"DESCRIBE {table}").fetchall()]
    selected = [c for c in columns if c in available]
    return con.execute(f"SELECT {', '.join(selected)} FROM {table}").df()


@logged
def replace_rows(engine: Engine, model, df: pd.DataFrame) -> int:
    with engine.begin() as conn:
        return replace_frame(conn, model, df)


@logged
def import_warehouse(
        client,
        engine: Engine,
        name: str,
        bucket: str,
        key: str | None,
        tables: list,
    ) -> dict[str, int]:
    pull_warehouse(client, name, bucket, key=key)
    db_path = ROOT_PATH / "data" / "warehouse" / f"{name}.duckdb"
    if not db_path.exists():
        return {}
    counts = {}
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        for table, model in tables:
            df = read_table(con, table, model_columns(model))
            if df is not None:
                counts[model.__tablename__] = replace_rows(engine, model, df)
    finally:
        con.close()
    return counts


@logged
def import_assets(client, engine: Engine) -> int:
    if not object_exists(client, BUCKET_READY, INFO_KEY):
        return 0
    body = client.get_object(Bucket=BUCKET_READY, Key=INFO_KEY)["Body"].read()
    df = pd.read_csv(io.BytesIO(body))
    df = df[[c for c in model_columns(Asset) if c in df.columns]].drop_duplicates(subset="symbol")
    return replace_rows(engine, Asset, df)


@logged
def main(engine: Engine | None = None) -> dict[str, int]:
    engine = engine or get_engine()
    client = get_client()
    counts = {Asset.__tablename__: import_assets(client, engine)}
    for name, bucket, key, tables in WAREHOUSES:
        counts.update(import_warehouse(client, engine, name, bucket, key, tables))
    return counts


if __name__ == "__main__":
    main()
