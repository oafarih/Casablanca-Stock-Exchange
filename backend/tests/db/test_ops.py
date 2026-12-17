from datetime import date

import pandas as pd
import pytest

from app.db.models import BulletinIndex, IngestedReport
from app.db.ops import (
    already_ingested,
    count_rows,
    insert_frame,
    mark_ingested,
    read_frame,
    replace_frame,
)


def _index_frame(*closes):
    return pd.DataFrame(
        {"date": [date(2025, 1, 2)] * len(closes), "asset": ["MASI"] * len(closes), "close": closes}
    )


@pytest.mark.postgres
def test_insert_frame_ignores_unknown_columns_and_reads_back(pg_engine):
    df = _index_frame(1.0, float("nan")).assign(extra="ignored")
    with pg_engine.begin() as conn:
        assert insert_frame(conn, BulletinIndex, df) == 2
    with pg_engine.connect() as conn:
        frame = read_frame(conn, BulletinIndex)
    assert list(frame.columns) == ["date", "asset", "close"]
    assert frame["close"].isna().sum() == 1


@pytest.mark.postgres
def test_replace_frame_swaps_all_rows(pg_engine):
    with pg_engine.begin() as conn:
        insert_frame(conn, BulletinIndex, _index_frame(1.0, 2.0, 3.0))
        assert replace_frame(conn, BulletinIndex, _index_frame(4.0)) == 1
        assert count_rows(conn, BulletinIndex) == 1


@pytest.mark.postgres
def test_mark_ingested_is_idempotent(pg_engine):
    key = "reports/2025-01-02_daily_report.pdf"
    with pg_engine.begin() as conn:
        assert already_ingested(conn, IngestedReport, key) is False
        mark_ingested(conn, IngestedReport, key, report_date=date(2025, 1, 2))
        mark_ingested(conn, IngestedReport, key, report_date=date(2025, 1, 2))
        assert already_ingested(conn, IngestedReport, key) is True
        assert count_rows(conn, IngestedReport) == 1
