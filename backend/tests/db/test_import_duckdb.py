from datetime import date, datetime

import duckdb
import pandas as pd
import pytest
from sqlalchemy import func, select

from app.constants import BUCKET_EXTRACTED, BUCKET_READY, BUCKET_SCRAPED
from app.db.import_duckdb import main, read_table
from app.db.models import (
    Asset,
    BulletinIndex,
    BulletinPrice,
    BulletinTransaction,
    Holiday,
    IngestedReport,
    MarketDaily,
    NewsArticle,
)
from app.db.ops import model_columns, to_records


def _write_reports_warehouse(path):
    con = duckdb.connect(str(path))
    con.execute("""
        CREATE TABLE fact_prices (
            isin VARCHAR, asset VARCHAR, number_of_shares BIGINT,
            sector_abbreviation VARCHAR, par_value BIGINT, open DOUBLE, close DOUBLE,
            high DOUBLE, low DOUBLE, best_bid DOUBLE, best_offer DOUBLE, date DATE
        )
    """)
    con.execute("""
        INSERT INTO fact_prices VALUES
        ('MA0000011', 'ATTIJARIWAFA BANK', 215140839, 'BNQ', 10,
         500.0, 510.5, 512.0, 498.0, 510.0, NULL, '2025-01-02'),
        ('MA0000012', 'MAROC TELECOM', 879095340, 'TEL', 6,
         100.0, 101.0, 102.0, 99.0, NULL, 101.5, '2025-01-02')
    """)
    con.execute("""
        CREATE TABLE fact_transactions (
            asset VARCHAR, price DOUBLE, quantity DOUBLE, quantity_mad DOUBLE,
            number_of_contracts DOUBLE, market VARCHAR, date DATE
        )
    """)
    con.execute("""
        INSERT INTO fact_transactions VALUES
        ('MAROC TELECOM', 101.0, 10, 1010, 1, 'Central', '2025-01-02')
    """)
    con.execute("CREATE TABLE fact_index (asset VARCHAR, close DOUBLE, date DATE)")
    con.execute("INSERT INTO fact_index VALUES ('MASI', 15000.5, '2025-01-02')")
    con.execute("""
        CREATE TABLE _ingested_reports (
            source_key VARCHAR PRIMARY KEY, report_date DATE,
            ingested_at TIMESTAMP DEFAULT current_timestamp
        )
    """)
    con.execute("""
        INSERT INTO _ingested_reports (source_key, report_date)
        VALUES ('reports/2025-01-02_daily_report.pdf', '2025-01-02')
    """)
    con.close()


def _write_news_warehouse(path):
    con = duckdb.connect(str(path))
    con.execute("""
        CREATE TABLE articles (
            url VARCHAR PRIMARY KEY, category VARCHAR, title VARCHAR, date VARCHAR,
            lead VARCHAR, body VARCHAR, image_url VARCHAR, tags VARCHAR[],
            title_listing VARCHAR, date_listing VARCHAR, author_listing VARCHAR,
            excerpt_listing VARCHAR, error VARCHAR
        )
    """)
    con.execute("""
        INSERT INTO articles (url, title, tags)
        VALUES ('https://boursenews.ma/article/a', 'Hausse du MASI', ['masi', 'bourse']),
               ('https://boursenews.ma/article/b', 'Sans tags', NULL)
    """)
    con.close()


def _write_holidays_warehouse(path):
    con = duckdb.connect(str(path))
    con.execute("""
        CREATE TABLE fact_holidays (
            date DATE, label VARCHAR, nature VARCHAR, is_confirmed BOOLEAN, scraped_at TIMESTAMP
        )
    """)
    con.execute("""
        INSERT INTO fact_holidays VALUES
        ('2025-01-01', 'Nouvel An', 'Fixe', true, '2025-01-01 10:00:00')
    """)
    con.close()


def _upload(s3_client, tmp_path, bucket, key, writer):
    local = tmp_path / "upload.duckdb"
    local.unlink(missing_ok=True)
    writer(local)
    s3_client.upload_file(str(local), bucket, key)
    local.unlink()


def test_model_columns_skips_surrogate_id():
    assert "id" not in model_columns(BulletinPrice)
    assert model_columns(BulletinIndex) == ["date", "asset", "close"]


def test_read_table_returns_none_for_missing_table(tmp_path):
    con = duckdb.connect(str(tmp_path / "empty.duckdb"))
    assert read_table(con, "fact_prices", ["asset"]) is None
    con.close()


def test_read_table_selects_only_known_columns(tmp_path):
    con = duckdb.connect(str(tmp_path / "w.duckdb"))
    con.execute("CREATE TABLE t (asset VARCHAR, close DOUBLE, extra INT)")
    con.execute("INSERT INTO t VALUES ('MASI', 1.0, 7)")
    df = read_table(con, "t", ["date", "asset", "close"])
    con.close()
    assert list(df.columns) == ["asset", "close"]


def test_to_records_turns_missing_values_into_none():
    df = pd.DataFrame({"a": [1.0, float("nan")], "b": ["x", None]})
    assert to_records(df) == [{"a": 1.0, "b": "x"}, {"a": None, "b": None}]


@pytest.mark.postgres
def test_main_imports_every_warehouse_and_replaces_on_rerun(
        s3_client, tmp_path, pg_engine
    ):
    s3_client.put_object(
        Bucket=BUCKET_READY,
        Key="info.csv",
        Body=(
            b"exchange,symbol,type,asset,sector,sector_abbreviation\n"
            b"CSEMA,ATW,stock,ATTIJARIWAFA BANK,Banques,BNQ\n"
            b"CSEMA,MASI,index,MASI,,\n"
        ),
    )
    _upload(s3_client, tmp_path, BUCKET_EXTRACTED, "reports.duckdb", _write_reports_warehouse)
    _upload(s3_client, tmp_path, BUCKET_SCRAPED, "news/boursenews.duckdb", _write_news_warehouse)
    _upload(s3_client, tmp_path, BUCKET_SCRAPED, "holidays/holidays.duckdb", _write_holidays_warehouse)

    counts = main(engine=pg_engine)
    main(engine=pg_engine)

    assert counts == {
        "assets": 2,
        "bulletin_prices": 2,
        "bulletin_transactions": 1,
        "bulletin_index": 1,
        "ingested_reports": 1,
        "news_articles": 2,
        "holidays": 1,
    }
    with pg_engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(BulletinPrice)).scalar() == 2
        assert conn.execute(select(func.count()).select_from(BulletinTransaction)).scalar() == 1
        assert conn.execute(select(func.count()).select_from(MarketDaily)).scalar() == 0
        price = conn.execute(
            select(BulletinPrice).where(BulletinPrice.asset == "ATTIJARIWAFA BANK")
        ).one()
        assert price.date == date(2025, 1, 2)
        assert price.close == 510.5
        assert price.best_offer is None
        tags = conn.execute(
            select(NewsArticle.tags).order_by(NewsArticle.url)
        ).scalars().all()
        assert tags == [["masi", "bourse"], None]
        holiday = conn.execute(select(Holiday)).one()
        assert holiday.scraped_at == datetime(2025, 1, 1, 10, 0)
        report = conn.execute(select(IngestedReport)).one()
        assert report.report_date == date(2025, 1, 2)
        symbols = conn.execute(select(Asset.symbol).order_by(Asset.symbol)).scalars().all()
        assert symbols == ["ATW", "MASI"]
