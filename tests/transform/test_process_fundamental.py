import duckdb
import pandas as pd
import pytest

from src.constants import (
    BALANCE_SHEET_COLUMNS,
    CASH_FLOW_COLUMNS,
    INCOME_STATEMENT_COLUMNS,
)
from src.transform.process_fundamental import ProcessFundamental


def _all_industries_union_columns(mapping):
    cols = set()
    for groups in mapping.values():
        for group in groups.values():
            cols.update(group)
    return cols


@pytest.fixture
def process_fundamental():
    income_statement = pd.DataFrame(
        [
            {
                "symbol": "ATW",
                "fiscal_period": "2022",
                "total_revenue": 1000,
                "oper_income": 300,
                "net_income": 200,
                "ebitda": pd.NA,
            },
            {
                "symbol": "ATW",
                "fiscal_period": "2023",
                "total_revenue": 1200,
                "oper_income": 360,
                "net_income": 240,
                "ebitda": pd.NA,
            },
            {
                "symbol": "IAM",
                "fiscal_period": "2022",
                "total_revenue": 2000,
                "oper_income": 600,
                "net_income": 400,
                "ebitda": 700,
            },
            {
                "symbol": "IAM",
                "fiscal_period": "2023",
                "total_revenue": 2400,
                "oper_income": 720,
                "net_income": 480,
                "ebitda": 840,
            },
        ]
    )
    balance_sheet = pd.DataFrame(
        [
            {
                "symbol": "ATW",
                "fiscal_period": "2022",
                "total_assets": 5000,
                "total_liabilities": 4000,
                "total_equity": 1000,
                "net_debt": pd.NA,
            },
            {
                "symbol": "ATW",
                "fiscal_period": "2023",
                "total_assets": 5500,
                "total_liabilities": 4100,
                "total_equity": 1400,
                "net_debt": pd.NA,
            },
            {
                "symbol": "IAM",
                "fiscal_period": "2022",
                "total_assets": 8000,
                "total_liabilities": 3000,
                "total_equity": 5000,
                "net_debt": 1000,
            },
            {
                "symbol": "IAM",
                "fiscal_period": "2023",
                "total_assets": 8500,
                "total_liabilities": 3200,
                "total_equity": 5300,
                "net_debt": 1100,
            },
        ]
    )
    cash_flow_statement = pd.DataFrame(
        [
            {
                "symbol": "ATW",
                "fiscal_period": "2022",
                "cash_f_operating_activities": 250,
                "cash_f_investing_activities": -100,
                "cash_f_financing_activities": -50,
                "free_cash_flow": 150,
            },
            {
                "symbol": "ATW",
                "fiscal_period": "2023",
                "cash_f_operating_activities": 280,
                "cash_f_investing_activities": -120,
                "cash_f_financing_activities": -60,
                "free_cash_flow": 160,
            },
            {
                "symbol": "IAM",
                "fiscal_period": "2022",
                "cash_f_operating_activities": 500,
                "cash_f_investing_activities": -200,
                "cash_f_financing_activities": -100,
                "free_cash_flow": 350,
            },
            {
                "symbol": "IAM",
                "fiscal_period": "2023",
                "cash_f_operating_activities": 560,
                "cash_f_investing_activities": -220,
                "cash_f_financing_activities": -110,
                "free_cash_flow": 380,
            },
        ]
    )
    cash_flow_statement["cash_flow"] = (
        cash_flow_statement["cash_f_operating_activities"]
        + cash_flow_statement["cash_f_investing_activities"]
        + cash_flow_statement["cash_f_financing_activities"]
    )

    df = pd.DataFrame(
        [
            {
                "symbol": "ATW",
                "fiscal_period": "2022",
                "industry": "Banking",
                "income_tax": 50,
                "total_debt": 2000,
            },
            {
                "symbol": "ATW",
                "fiscal_period": "2023",
                "industry": "Banking",
                "income_tax": 60,
                "total_debt": 2100,
            },
            {
                "symbol": "IAM",
                "fiscal_period": "2022",
                "industry": "Other",
                "income_tax": 100,
                "total_debt": 1500,
                "total_receivables_net": 600,
                "cash_n_short_term_invest": 300,
                "total_inventory": 200,
                "prepaid_expenses": 50,
                "other_current_assets_total": 50,
                "short_term_debt": 200,
                "accounts_payable": 300,
                "income_tax_payable": 50,
                "dividends_payable": 20,
                "accrued_payroll": 30,
                "deferred_income_current": 0,
                "other_current_liabilities": 0,
            },
            {
                "symbol": "IAM",
                "fiscal_period": "2023",
                "industry": "Other",
                "income_tax": 120,
                "total_debt": 1600,
                "total_receivables_net": 650,
                "cash_n_short_term_invest": 320,
                "total_inventory": 210,
                "prepaid_expenses": 55,
                "other_current_assets_total": 55,
                "short_term_debt": 210,
                "accounts_payable": 320,
                "income_tax_payable": 55,
                "dividends_payable": 22,
                "accrued_payroll": 33,
                "deferred_income_current": 0,
                "other_current_liabilities": 0,
            },
        ]
    )

    this_year = pd.Timestamp.now().year
    dividends = pd.DataFrame(
        [
            {
                "symbol": "ATW",
                "dividend_ex_date": pd.Timestamp(year=this_year, month=2, day=1),
                "dividend_payment_date": pd.Timestamp(year=this_year, month=3, day=1),
                "dividend_type": "Regular Cash",
                "dividend_amount": 5.0,
            },
            {
                "symbol": "IAM",
                "dividend_ex_date": pd.Timestamp(year=this_year, month=3, day=1),
                "dividend_payment_date": pd.Timestamp(year=this_year, month=4, day=1),
                "dividend_type": "Regular Cash",
                "dividend_amount": 10.0,
            },
            {
                "symbol": "IAM",
                "dividend_ex_date": pd.Timestamp(year=this_year - 1, month=2, day=1),
                "dividend_payment_date": pd.Timestamp(
                    year=this_year - 1, month=3, day=1
                ),
                "dividend_type": "Regular Cash",
                "dividend_amount": 8.0,
            },
        ]
    )

    prices = pd.DataFrame(
        [
            {"symbol": "ATW", "close": 100.0, "market_capitalization": 100_000.0},
            {"symbol": "IAM", "close": 200.0, "market_capitalization": 1_000_000.0},
        ]
    )

    pf = ProcessFundamental.__new__(ProcessFundamental)
    pf.df = df
    pf.dividends = dividends
    pf.income_statement = income_statement
    pf.balance_sheet = balance_sheet
    pf.cash_flow_statement = cash_flow_statement
    pf.get_prices = lambda: prices
    return pf


def _kpi_row(kpis, symbol):
    return kpis.loc[kpis["symbol"] == symbol].iloc[0]


def test_process_kpis_keeps_one_row_per_symbol_at_latest_period(process_fundamental):
    process_fundamental.market_data = process_fundamental.process_market_data()
    kpis = process_fundamental.process_kpis()

    assert sorted(kpis["symbol"]) == ["ATW", "IAM"]
    assert "fiscal_period" not in kpis.columns


def test_fundamentals_based_kpis(process_fundamental):
    process_fundamental.market_data = process_fundamental.process_market_data()
    kpis = process_fundamental.process_kpis()

    atw = _kpi_row(kpis, "ATW")
    assert atw["oper_margin"] == pytest.approx(0.3)
    assert atw["net_margin"] == pytest.approx(0.2)
    assert atw["roe"] == pytest.approx(240 / 1400)
    assert atw["roa"] == pytest.approx(240 / 5500)
    assert atw["roic"] == pytest.approx(420 / 3500)
    assert atw["debt_to_equity"] == pytest.approx(1.5)
    assert atw["asset_turnover"] == pytest.approx(1200 / 5500)
    assert pd.isna(atw["current_ratio"])
    assert pd.isna(atw["receivables_turnover"])
    assert atw["revenue_cagr"] == pytest.approx(0.2)
    assert atw["equity_cagr"] == pytest.approx(0.4)
    assert atw["revenue_growth"] == pytest.approx(0.2)
    assert atw["equity_growth"] == pytest.approx(0.4)

    iam = _kpi_row(kpis, "IAM")
    assert iam["current_ratio"] == pytest.approx(1290 / 640)
    assert iam["quick_ratio"] == pytest.approx(1080 / 640)
    assert iam["receivables_turnover"] == pytest.approx(2400 / 650)


def test_market_based_kpis(process_fundamental):
    process_fundamental.market_data = process_fundamental.process_market_data()
    kpis = process_fundamental.process_kpis()

    atw = _kpi_row(kpis, "ATW")
    assert atw["p/e"] == pytest.approx(100_000 / 240)
    assert atw["p/s"] == pytest.approx(100_000 / 1200)
    assert atw["p/b"] == pytest.approx(100_000 / 1400)
    assert atw["p/fcf"] == pytest.approx(100_000 / 160)
    assert atw["p/cf"] == pytest.approx(100_000 / 100)
    assert pd.isna(atw["ev/s"])
    assert atw["eps"] == pytest.approx(240 / 1000)
    assert atw["dividend_yield"] == pytest.approx(0.05)
    assert atw["dividend_payout"] == pytest.approx(5 * 1000 / 240)

    iam = _kpi_row(kpis, "IAM")
    assert iam["ev/s"] == pytest.approx((1_000_000 + 1100) / 2400)
    assert iam["dividend_yield"] == pytest.approx(0.05)
    assert iam["dividend_payout"] == pytest.approx(10 * 5000 / 480)


def test_process_market_data_derives_number_of_shares(process_fundamental):
    market_data = process_fundamental.process_market_data()
    atw = market_data.loc[market_data["symbol"] == "ATW"].iloc[0]
    assert atw["number_of_shares"] == 1000

    iam = market_data.loc[market_data["symbol"] == "IAM"].iloc[0]
    assert iam["number_of_shares"] == 5000


def test_process_market_data_excludes_dividends_from_prior_years(process_fundamental):
    market_data = process_fundamental.process_market_data()
    iam = market_data.loc[market_data["symbol"] == "IAM"].iloc[0]
    assert iam["dividend_amount"] == pytest.approx(10.0)


def test_income_statement_selects_columns_per_industry_from_real_constants():
    all_cols = _all_industries_union_columns(INCOME_STATEMENT_COLUMNS)

    row_banking = {c: 10.0 for c in all_cols}
    row_banking.update(
        {"symbol": "ATW", "fiscal_period": "2023", "industry": "Banking"}
    )
    row_other = {c: 10.0 for c in all_cols}
    row_other.update({"symbol": "IAM", "fiscal_period": "2023", "industry": "Other"})

    pf = ProcessFundamental.__new__(ProcessFundamental)
    pf.df = pd.DataFrame([row_banking, row_other])

    statement, _total_revenue, _oper_income, _net_income = pf.process_income_statement()

    atw_row = statement.loc[statement["symbol"] == "ATW"].iloc[0]
    iam_row = statement.loc[statement["symbol"] == "IAM"].iloc[0]
    assert pd.isna(atw_row["ebitda"])
    assert iam_row["ebitda"] == 10.0


def test_balance_sheet_selects_columns_per_industry_from_real_constants():
    all_cols = _all_industries_union_columns(BALANCE_SHEET_COLUMNS)

    row_banking = {c: 10.0 for c in all_cols}
    row_banking.update(
        {"symbol": "ATW", "fiscal_period": "2023", "industry": "Banking"}
    )
    row_other = {c: 10.0 for c in all_cols}
    row_other.update({"symbol": "IAM", "fiscal_period": "2023", "industry": "Other"})

    pf = ProcessFundamental.__new__(ProcessFundamental)
    pf.df = pd.DataFrame([row_banking, row_other])

    statement, _total_assets, _total_liabilities, _total_equity = (
        pf.process_balance_sheet()
    )

    atw_row = statement.loc[statement["symbol"] == "ATW"].iloc[0]
    iam_row = statement.loc[statement["symbol"] == "IAM"].iloc[0]
    assert atw_row["tier1_capital"] == 10.0
    assert pd.isna(atw_row["net_debt"])
    assert pd.isna(iam_row["tier1_capital"])
    assert iam_row["net_debt"] == 10.0


def test_cash_flow_statement_computes_cash_flow_sum_from_real_constants():
    all_cols = _all_industries_union_columns(CASH_FLOW_COLUMNS)
    row = {c: 10.0 for c in all_cols}
    row.update({"symbol": "IAM", "fiscal_period": "2023", "industry": "Other"})

    pf = ProcessFundamental.__new__(ProcessFundamental)
    pf.df = pd.DataFrame([row])

    statement, _cash_operating, _cash_investing, _cash_financing = (
        pf.process_cash_flow_statement()
    )
    assert statement.iloc[0]["cash_flow"] == pytest.approx(30.0)


def test_get_prices_returns_only_latest_date(s3_client, warehouse_path):
    con = duckdb.connect(str(warehouse_path / "market.duckdb"))
    con.execute("CREATE TABLE fact_market (symbol VARCHAR, date DATE, close DOUBLE)")
    con.execute(
        "INSERT INTO fact_market VALUES ('ATW', '2025-01-13', 90.0), ('ATW', '2025-01-14', 95.0)"
    )
    con.close()

    pf = ProcessFundamental.__new__(ProcessFundamental)
    prices = pf.get_prices()
    assert len(prices) == 1
    assert prices.iloc[0]["close"] == 95.0


def test_save_fundamentals_writes_all_tables(
        process_fundamental, s3_client, warehouse_path
    ):
    process_fundamental.market_data = process_fundamental.process_market_data()
    process_fundamental.kpis = process_fundamental.process_kpis()
    (
        process_fundamental.total_revenue,
        process_fundamental.oper_income,
        process_fundamental.net_income,
    ) = (
        process_fundamental.income_statement,
        process_fundamental.income_statement,
        process_fundamental.income_statement,
    )
    (
        process_fundamental.total_assets,
        process_fundamental.total_liabilities,
        process_fundamental.total_equity,
    ) = (
        process_fundamental.balance_sheet,
        process_fundamental.balance_sheet,
        process_fundamental.balance_sheet,
    )
    (
        process_fundamental.cash_operating,
        process_fundamental.cash_investing,
        process_fundamental.cash_financing,
    ) = (
        process_fundamental.cash_flow_statement,
        process_fundamental.cash_flow_statement,
        process_fundamental.cash_flow_statement,
    )

    process_fundamental.save_fundamentals()

    obj = s3_client.get_object(Bucket="cse-ready", Key="fundamental.duckdb")
    assert obj["ContentLength"] > 0

    con = duckdb.connect(str(warehouse_path / "fundamental.duckdb"), read_only=True)
    tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    con.close()
    assert {
        "fact_income_statement",
        "fact_income_statement_total_revenue",
        "fact_income_statement_oper_income",
        "fact_income_statement_net_income",
        "fact_balance_sheet",
        "fact_balance_sheet_total_assets",
        "fact_balance_sheet_total_liabilities",
        "fact_balance_sheet_total_equity",
        "fact_cash_flow_statement",
        "fact_cash_flow_statement_cash_operating",
        "fact_cash_flow_statement_cash_investing",
        "fact_cash_flow_statement_cash_financing",
        "fact_kpis",
    }.issubset(tables)
