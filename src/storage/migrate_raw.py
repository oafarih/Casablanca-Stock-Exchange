import json
import re

import duckdb
import pandas as pd

from src.constants import ROOT_PATH, BUCKET_SCRAPED, BUCKET_READY
from src.scrape.scrape_boursenews import NEWS_WAREHOUSE_NAME, NEWS_KEY, ensure_articles_table, insert_articles
from src.storage.client import get_client, object_exists
from src.storage.warehouse import WAREHOUSE_PATH, pull_warehouse, push_warehouse

DAILY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}_daily_report\.pdf$")

OHLCV_WAREHOUSE_NAME = "tv_ohlcv"
OHLCV_TYPE_INFO = {
    "stocks": "fact_stock_ohlcv",
    "indices": "fact_index_ohlcv",
}

def migrate_daily(client) -> tuple[int, int, int]:
    src_dir = ROOT_PATH / "data" / "raw" / "daily"
    files = sorted(src_dir.glob("*.pdf")) if src_dir.exists() else []
    print(f"Daily: found {len(files)} PDF(s) in {src_dir}")

    uploaded = skipped = unrecognized = 0
    for f in files:
        if not DAILY_RE.match(f.name):
            print(f"  Skipping unrecognized filename: {f.name}")
            unrecognized += 1
            continue

        key = f"daily_bulletins/{f.name}"
        if object_exists(client, BUCKET_SCRAPED, key):
            skipped += 1
            continue

        client.upload_file(str(f), BUCKET_SCRAPED, key, ExtraArgs={"ContentType": "application/pdf"})
        print(f"  Uploaded {f.name} -> {BUCKET_SCRAPED}/{key}")
        uploaded += 1

    print(f"Daily: {uploaded} uploaded, {skipped} already present, {unrecognized} skipped (unrecognized name)")
    return uploaded, skipped, unrecognized

def migrate_info_csv(client) -> None:
    info_path = ROOT_PATH / "data" / "raw" / "ohlcv" / "info.csv"
    if not info_path.exists():
        print(f"info.csv not found at {info_path}, skipping.")
        return

    client.upload_file(str(info_path), BUCKET_READY, "info.csv", ExtraArgs={"ContentType": "text/csv"})
    print(f"Uploaded {info_path.name} -> {BUCKET_READY}/info.csv")

def migrate_financials(client) -> tuple[int, int]:
    src_dir = ROOT_PATH / "data" / "raw" / "financials"
    files = sorted(src_dir.glob("*.json")) if src_dir.exists() else []
    print(f"Financials: found {len(files)} JSON file(s) in {src_dir}")

    uploaded = skipped = 0
    for f in files:
        key = f"tv_financials/{f.name}"
        if object_exists(client, BUCKET_SCRAPED, key):
            skipped += 1
            continue

        client.upload_file(str(f), BUCKET_SCRAPED, key, ExtraArgs={"ContentType": "application/json"})
        print(f"  Uploaded {f.name} -> {BUCKET_SCRAPED}/{key}")
        uploaded += 1

    print(f"Financials: {uploaded} uploaded, {skipped} already present")
    return uploaded, skipped

def migrate_news(client) -> None:
    json_path = ROOT_PATH / "data" / "raw" / "news" / "boursenews.json"
    if not json_path.exists():
        print(f"boursenews.json not found at {json_path}, skipping.")
        return

    articles = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(articles, list):
        print(f"{json_path} does not contain a JSON list, skipping.")
        return
    print(f"News: found {len(articles)} article(s) in {json_path}")

    pull_warehouse(client, NEWS_WAREHOUSE_NAME, BUCKET_SCRAPED, key=NEWS_KEY)
    con = duckdb.connect(str(WAREHOUSE_PATH / f"{NEWS_WAREHOUSE_NAME}.duckdb"))
    ensure_articles_table(con)

    inserted = insert_articles(con, articles)
    con.close()

    print(f"News: inserted {inserted} new row(s), {len(articles) - inserted} already present")
    push_warehouse(client, NEWS_WAREHOUSE_NAME, BUCKET_SCRAPED, key=NEWS_KEY)

def _ensure_ohlcv_table(con, table: str) -> None:
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {table} (
            Symbol VARCHAR,
            Exchange VARCHAR,
            Asset VARCHAR,
            Time DATE,
            Open DOUBLE,
            High DOUBLE,
            Low DOUBLE,
            Close DOUBLE,
            Volume DOUBLE
        )
    """)

def migrate_ohlcv(client) -> None:
    info_path = ROOT_PATH / "data" / "raw" / "ohlcv" / "info.csv"
    if not info_path.exists():
        print(f"info.csv not found at {info_path}, cannot map symbols to Exchange/Asset. Skipping OHLCV migration.")
        return
    df_info = pd.read_csv(info_path)

    pull_warehouse(client, OHLCV_WAREHOUSE_NAME, BUCKET_READY)
    con = duckdb.connect(str(WAREHOUSE_PATH / f"{OHLCV_WAREHOUSE_NAME}.duckdb"))
    for table in OHLCV_TYPE_INFO.values():
        _ensure_ohlcv_table(con, table)

    any_migrated = False
    for type_, table in OHLCV_TYPE_INFO.items():
        src_dir = ROOT_PATH / "data" / "raw" / "ohlcv" / type_
        files = sorted(src_dir.glob("*.csv")) if src_dir.exists() else []
        if not files:
            print(f"{type_}: no CSVs found in {src_dir}, skipping.")
            continue

        existing = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        if existing > 0:
            print(f"{type_}: {table} already has {existing} row(s) — skipping (already migrated).")
            continue

        info_lookup = {
            row.Symbol: (row.Exchange, row.Asset)
            for row in df_info[df_info["Type"] == type_].itertuples()
        }

        frames = []
        unmatched = 0
        for f in files:
            symbol = f.stem
            if symbol not in info_lookup:
                print(f"  {symbol}: not found in info.csv for type={type_}, skipping file.")
                unmatched += 1
                continue
            exchange, asset = info_lookup[symbol]
            df = pd.read_csv(f)
            df["Time"] = pd.to_datetime(df["Time"]).dt.date
            df["Symbol"] = symbol
            df["Exchange"] = exchange
            df["Asset"] = asset
            df = df[["Symbol", "Exchange", "Asset", "Time", "Open", "High", "Low", "Close", "Volume"]]
            frames.append(df)

        if not frames:
            print(f"{type_}: no CSVs matched info.csv, nothing to migrate.")
            continue

        combined = pd.concat(frames, ignore_index=True)
        con.execute(f"INSERT INTO {table} SELECT * FROM combined")
        any_migrated = True
        print(
            f"{type_}: migrated {len(frames)} symbol(s), {len(combined)} row(s) "
            f"-> {table}; {unmatched} unmatched file(s) skipped"
        )

    con.close()

    if any_migrated:
        push_warehouse(client, OHLCV_WAREHOUSE_NAME, BUCKET_READY)
    else:
        print("Nothing migrated — warehouse file not re-uploaded.")

def main():
    client = get_client()
    #migrate_daily(client)
    #migrate_info_csv(client)
    #migrate_ohlcv(client)
    #migrate_financials(client)
    #migrate_news(client)


if __name__ == "__main__":
    main()
