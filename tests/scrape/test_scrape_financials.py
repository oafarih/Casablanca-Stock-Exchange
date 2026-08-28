import io

import pandas as pd

from src.scrape.scrape_financials import get_symbols


def test_get_symbols_builds_exchange_dash_symbol_for_stocks_only(s3_client):
    df_info = pd.DataFrame(
        [
            {
                "Exchange": "CSE",
                "Symbol": "IAM",
                "Type": "stocks",
                "Asset": "ITISSALAT AL-MAGHRIB",
            },
            {
                "Exchange": "CSE",
                "Symbol": "ATW",
                "Type": "stocks",
                "Asset": "ATTIJARIWAFA BANK",
            },
            {"Exchange": "CSE", "Symbol": "MASI", "Type": "indices", "Asset": "MASI"},
        ]
    )
    buf = io.BytesIO()
    df_info.to_csv(buf, index=False)
    s3_client.put_object(Bucket="cse-ready", Key="info.csv", Body=buf.getvalue())

    symbols = get_symbols(s3_client)
    assert symbols == ["CSE-IAM", "CSE-ATW"]


def test_get_symbols_returns_empty_list_when_no_stocks(s3_client):
    df_info = pd.DataFrame(
        [{"Exchange": "CSE", "Symbol": "MASI", "Type": "indices", "Asset": "MASI"}]
    )
    buf = io.BytesIO()
    df_info.to_csv(buf, index=False)
    s3_client.put_object(Bucket="cse-ready", Key="info.csv", Body=buf.getvalue())

    assert get_symbols(s3_client) == []
