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


class ProcessFinancials:
    def __init__(self) -> None:
        client = get_client()
        pull_warehouse(client, TV_FINANCIALS_WAREHOUSE_NAME, BUCKET_EXTRACTED)
        con = duckdb.connect(
            str(
                ROOT_PATH
                / "data"
                / "warehouse"
                / f"{TV_FINANCIALS_WAREHOUSE_NAME}.duckdb"
            ),
            read_only=True,
        )
        try:
            self.dividends = self.get_dividends(con)
            self.df = self.get_financials(con)
        finally:
            con.close()

        self.df["Industry"] = self.df["Symbol"].map(SYMBOLS_INDUSTRY).fillna("Other")

        (
            self.income_statement,
            self.total_revenue,
            self.oper_income,
            self.net_income,
        ) = self.process_income_statement()
        (
            self.balance_sheet,
            self.total_assets,
            self.total_liabilities,
            self.total_equity,
        ) = self.process_balance_sheet()
        (
            self.cash_flow_statement,
            self.cash_operating,
            self.cash_investing,
            self.cash_financing,
        ) = self.process_cash_flow_statement()

        self.market_data = self.process_market_data()
        self.kpis = self.process_kpis()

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

    # ---------- industry-specific column selection ----------

    def _select_by_industry(self, columns_by_industry: dict) -> pd.DataFrame:
        frames = [
            self.df.loc[
                self.df["Industry"] == industry, ["Symbol", "fiscal_period"] + cols
            ]
            for industry, cols in columns_by_industry.items()
        ]
        return pd.concat(frames, ignore_index=True)

    def process_income_statement(self):
        statement = self._select_by_industry(
            {k: v["statement"] for k, v in INCOME_STATEMENT_COLUMNS.items()}
        )
        total_revenue = self._select_by_industry(
            {k: v["total_revenue"] for k, v in INCOME_STATEMENT_COLUMNS.items()}
        )
        oper_income = self._select_by_industry(
            {k: v["oper_income"] for k, v in INCOME_STATEMENT_COLUMNS.items()}
        )
        net_income = self._select_by_industry(
            {k: v["net_income"] for k, v in INCOME_STATEMENT_COLUMNS.items()}
        )
        return statement, total_revenue, oper_income, net_income

    def process_balance_sheet(self):
        statement = self._select_by_industry(
            {k: v["statement"] for k, v in BALANCE_SHEET_COLUMNS.items()}
        )
        total_assets = self._select_by_industry(
            {k: v["total_assets"] for k, v in BALANCE_SHEET_COLUMNS.items()}
        )
        total_liabilities = self._select_by_industry(
            {k: v["total_liabilities"] for k, v in BALANCE_SHEET_COLUMNS.items()}
        )
        total_equity = self._select_by_industry(
            {k: v["total_equity"] for k, v in BALANCE_SHEET_COLUMNS.items()}
        )
        return statement, total_assets, total_liabilities, total_equity

    def process_cash_flow_statement(self):
        statement = self._select_by_industry(
            {k: v["statement"] for k, v in CASH_FLOW_COLUMNS.items()}
        )
        cash_operating = self._select_by_industry(
            {k: v["cash_operating"] for k, v in CASH_FLOW_COLUMNS.items()}
        )
        cash_investing = self._select_by_industry(
            {k: v["cash_investing"] for k, v in CASH_FLOW_COLUMNS.items()}
        )
        cash_financing = self._select_by_industry(
            {k: v["cash_financing"] for k, v in CASH_FLOW_COLUMNS.items()}
        )

        statement = statement.copy()
        statement["cash_flow"] = (
            statement["cash_f_operating_activities"]
            + statement["cash_f_investing_activities"]
            + statement["cash_f_financing_activities"]
        )

        return statement, cash_operating, cash_investing, cash_financing

    # ---------- market data ----------

    def _latest_period(self, df: pd.DataFrame) -> pd.DataFrame:
        return (
            df.sort_values(["Symbol", "fiscal_period"])
            .groupby("Symbol", as_index=False)
            .last()
        )

    def process_market_data(self) -> pd.DataFrame:
        prices = self.get_prices()[["Symbol", "Close", "Market_Capitalization"]].copy()
        prices["Number_of_Shares"] = (
            prices["Market_Capitalization"] / prices["Close"]
        ).round()

        income = self._latest_period(self.income_statement)
        balance = self._latest_period(self.balance_sheet).drop(
            columns=["fiscal_period"]
        )
        cash_flow = self._latest_period(self.cash_flow_statement).drop(
            columns=["fiscal_period"]
        )

        df = prices.merge(income, on="Symbol", how="left")
        df = df.merge(balance, on="Symbol", how="left")
        df = df.merge(cash_flow, on="Symbol", how="left")

        current_year_start = pd.Timestamp.now().normalize().replace(month=1, day=1)
        dividends = (
            self.dividends.loc[
                self.dividends["dividend_payment_date"] >= current_year_start
            ]
            .groupby("Symbol", as_index=False)["dividend_amount"]
            .sum()
        )
        df = df.merge(dividends, on="Symbol", how="left")

        return df

    # ---------- KPIs ----------

    def _sum_available(self, df: pd.DataFrame, cols: list) -> pd.Series:
        return df[cols].sum(axis=1, min_count=1)

    def _clean_inf(self, kpi: pd.Series) -> pd.Series:
        return kpi.replace([np.inf, -np.inf], np.nan)

    def _other_current_liabilities(self) -> pd.DataFrame:
        other = self.df.loc[self.df["Industry"] == "Other"]
        current_liabilities = self._sum_available(
            other,
            [
                "short_term_debt",
                "accounts_payable",
                "income_tax_payable",
                "dividends_payable",
                "accrued_payroll",
                "deferred_income_current",
                "other_current_liabilities",
            ],
        )
        return other[["Symbol", "fiscal_period"]].assign(
            current_liabilities=current_liabilities
        )

    def get_oper_margin(self):
        kpi = self._clean_inf(
            self.income_statement["oper_income"]
            / self.income_statement["total_revenue"]
        )
        return self.income_statement[["Symbol", "fiscal_period"]].assign(
            oper_margin=kpi
        )

    def get_net_margin(self):
        kpi = self._clean_inf(
            self.income_statement["net_income"] / self.income_statement["total_revenue"]
        )
        return self.income_statement[["Symbol", "fiscal_period"]].assign(net_margin=kpi)

    def get_return_on_equity(self):
        merged = self.income_statement.merge(
            self.balance_sheet[["Symbol", "fiscal_period", "total_equity"]],
            on=["Symbol", "fiscal_period"],
        )
        kpi = self._clean_inf(merged["net_income"] / merged["total_equity"])
        return merged[["Symbol", "fiscal_period"]].assign(roe=kpi)

    def get_return_on_assets(self):
        merged = self.income_statement.merge(
            self.balance_sheet[["Symbol", "fiscal_period", "total_assets"]],
            on=["Symbol", "fiscal_period"],
        )
        kpi = self._clean_inf(merged["net_income"] / merged["total_assets"])
        return merged[["Symbol", "fiscal_period"]].assign(roa=kpi)

    def get_return_on_invested_capital(self):
        merged = (
            self.income_statement[["Symbol", "fiscal_period", "oper_income"]]
            .merge(
                self.df[["Symbol", "fiscal_period", "income_tax", "total_debt"]],
                on=["Symbol", "fiscal_period"],
            )
            .merge(
                self.balance_sheet[["Symbol", "fiscal_period", "total_equity"]],
                on=["Symbol", "fiscal_period"],
            )
        )
        nopat = merged["oper_income"] + merged["income_tax"]
        invested_capital = merged["total_debt"] + merged["total_equity"]
        kpi = self._clean_inf(nopat / invested_capital)
        return merged[["Symbol", "fiscal_period"]].assign(roic=kpi)

    def get_debt_to_equity(self):
        merged = self.balance_sheet[["Symbol", "fiscal_period", "total_equity"]].merge(
            self.df[["Symbol", "fiscal_period", "total_debt"]],
            on=["Symbol", "fiscal_period"],
        )
        kpi = self._clean_inf(merged["total_debt"] / merged["total_equity"])
        return merged[["Symbol", "fiscal_period"]].assign(debt_to_equity=kpi)

    def get_current_ratio(self):
        other = self.df.loc[self.df["Industry"] == "Other"]
        current_assets = self._sum_available(
            other,
            [
                "cash_n_short_term_invest",
                "total_receivables_net",
                "total_inventory",
                "prepaid_expenses",
                "other_current_assets_total",
            ],
        )
        merged = (
            other[["Symbol", "fiscal_period"]]
            .assign(current_assets=current_assets)
            .merge(self._other_current_liabilities(), on=["Symbol", "fiscal_period"])
        )
        kpi = self._clean_inf(merged["current_assets"] / merged["current_liabilities"])
        return merged[["Symbol", "fiscal_period"]].assign(current_ratio=kpi)

    def get_quick_ratio(self):
        other = self.df.loc[self.df["Industry"] == "Other"]
        quick_assets = self._sum_available(
            other,
            [
                "cash_n_short_term_invest",
                "total_receivables_net",
                "prepaid_expenses",
                "other_current_assets_total",
            ],
        )
        merged = (
            other[["Symbol", "fiscal_period"]]
            .assign(quick_assets=quick_assets)
            .merge(self._other_current_liabilities(), on=["Symbol", "fiscal_period"])
        )
        kpi = self._clean_inf(merged["quick_assets"] / merged["current_liabilities"])
        return merged[["Symbol", "fiscal_period"]].assign(quick_ratio=kpi)

    def get_asset_turnover(self):
        merged = self.income_statement[
            ["Symbol", "fiscal_period", "total_revenue"]
        ].merge(
            self.balance_sheet[["Symbol", "fiscal_period", "total_assets"]],
            on=["Symbol", "fiscal_period"],
        )
        kpi = self._clean_inf(merged["total_revenue"] / merged["total_assets"])
        return merged[["Symbol", "fiscal_period"]].assign(asset_turnover=kpi)

    def get_receivables_turnover(self):
        receivables = self.df.loc[
            self.df["Industry"].isin(["Other", "Real_Estate"]),
            ["Symbol", "fiscal_period", "total_receivables_net"],
        ]
        merged = self.income_statement[
            ["Symbol", "fiscal_period", "total_revenue"]
        ].merge(receivables, on=["Symbol", "fiscal_period"])
        kpi = self._clean_inf(merged["total_revenue"] / merged["total_receivables_net"])
        return merged[["Symbol", "fiscal_period"]].assign(receivables_turnover=kpi)

    def get_revenue_cagr(self):
        revenue = self.income_statement[
            ["Symbol", "fiscal_period", "total_revenue"]
        ].dropna(subset=["total_revenue"])
        revenue = revenue.sort_values(["Symbol", "fiscal_period"])
        first = revenue.groupby("Symbol").first()
        last = revenue.groupby("Symbol").last()
        merged = first.join(last, lsuffix="_first", rsuffix="_last").reset_index()

        years = merged["fiscal_period_last"].astype(int) - merged[
            "fiscal_period_first"
        ].astype(int)
        valid = (
            (merged["total_revenue_first"] > 0)
            & (merged["total_revenue_last"] > 0)
            & (years > 0)
        )

        kpi = pd.Series(np.nan, index=merged.index)
        kpi[valid] = (
            merged.loc[valid, "total_revenue_last"]
            / merged.loc[valid, "total_revenue_first"]
        ) ** (1 / years[valid]) - 1

        return merged[["Symbol"]].assign(
            fiscal_period=merged["fiscal_period_last"], revenue_cagr=kpi
        )

    def get_equity_cagr(self):
        equity = self.balance_sheet[["Symbol", "fiscal_period", "total_equity"]].dropna(
            subset=["total_equity"]
        )
        equity = equity.sort_values(["Symbol", "fiscal_period"])
        first = equity.groupby("Symbol").first()
        last = equity.groupby("Symbol").last()
        merged = first.join(last, lsuffix="_first", rsuffix="_last").reset_index()

        years = merged["fiscal_period_last"].astype(int) - merged[
            "fiscal_period_first"
        ].astype(int)
        valid = (
            (merged["total_equity_first"] > 0)
            & (merged["total_equity_last"] > 0)
            & (years > 0)
        )

        kpi = pd.Series(np.nan, index=merged.index)
        kpi[valid] = (
            merged.loc[valid, "total_equity_last"]
            / merged.loc[valid, "total_equity_first"]
        ) ** (1 / years[valid]) - 1

        return merged[["Symbol"]].assign(
            fiscal_period=merged["fiscal_period_last"], equity_cagr=kpi
        )

    def get_revenue_growth(self):
        kpi = self._clean_inf(
            self.income_statement.groupby("Symbol")["total_revenue"].pct_change()
        )
        return self.income_statement[["Symbol", "fiscal_period"]].assign(
            revenue_growth=kpi
        )

    def get_equity_growth(self):
        kpi = self._clean_inf(
            self.balance_sheet.groupby("Symbol")["total_equity"].pct_change()
        )
        return self.balance_sheet[["Symbol", "fiscal_period"]].assign(equity_growth=kpi)

    # ---------- market-based KPIs ----------

    def get_pe(self):
        kpi = self._clean_inf(
            self.market_data["Market_Capitalization"] / self.market_data["net_income"]
        )
        return self.market_data[["Symbol", "fiscal_period"]].assign(**{"P/E": kpi})

    def get_ps(self):
        kpi = self._clean_inf(
            self.market_data["Market_Capitalization"]
            / self.market_data["total_revenue"]
        )
        return self.market_data[["Symbol", "fiscal_period"]].assign(**{"P/S": kpi})

    def get_pb(self):
        kpi = self._clean_inf(
            self.market_data["Market_Capitalization"] / self.market_data["total_equity"]
        )
        return self.market_data[["Symbol", "fiscal_period"]].assign(**{"P/B": kpi})

    def get_pfcf(self):
        kpi = self._clean_inf(
            self.market_data["Market_Capitalization"]
            / self.market_data["free_cash_flow"]
        )
        return self.market_data[["Symbol", "fiscal_period"]].assign(**{"P/FCF": kpi})

    def get_pcf(self):
        kpi = self._clean_inf(
            self.market_data["Market_Capitalization"] / self.market_data["cash_flow"]
        )
        return self.market_data[["Symbol", "fiscal_period"]].assign(**{"P/CF": kpi})

    def get_ev_to_sales(self):
        ev = self.market_data["Market_Capitalization"] + self.market_data["net_debt"]
        kpi = self._clean_inf(ev / self.market_data["total_revenue"])
        return self.market_data[["Symbol", "fiscal_period"]].assign(**{"EV/S": kpi})

    def get_eps(self):
        kpi = self._clean_inf(
            self.market_data["net_income"] / self.market_data["Number_of_Shares"]
        )
        return self.market_data[["Symbol", "fiscal_period"]].assign(EPS=kpi)

    def get_dividend_yield(self):
        kpi = self._clean_inf(
            self.market_data["dividend_amount"]
            * self.market_data["Number_of_Shares"]
            / self.market_data["Market_Capitalization"]
        )
        return self.market_data[["Symbol", "fiscal_period"]].assign(dividend_yield=kpi)

    def get_dividend_payout(self):
        kpi = self._clean_inf(
            self.market_data["dividend_amount"]
            * self.market_data["Number_of_Shares"]
            / self.market_data["net_income"]
        )
        return self.market_data[["Symbol", "fiscal_period"]].assign(dividend_payout=kpi)

    # ---------- aggregated KPIs ----------

    def process_kpis(self) -> pd.DataFrame:
        kpi_frames = [
            self.get_oper_margin(),
            self.get_net_margin(),
            self.get_return_on_equity(),
            self.get_return_on_assets(),
            self.get_return_on_invested_capital(),
            self.get_debt_to_equity(),
            self.get_current_ratio(),
            self.get_quick_ratio(),
            self.get_asset_turnover(),
            self.get_receivables_turnover(),
            self.get_revenue_cagr(),
            self.get_equity_cagr(),
            self.get_revenue_growth(),
            self.get_equity_growth(),
            self.get_pe(),
            self.get_ps(),
            self.get_pb(),
            self.get_pfcf(),
            self.get_pcf(),
            self.get_ev_to_sales(),
            self.get_eps(),
            self.get_dividend_yield(),
            self.get_dividend_payout(),
        ]

        df = kpi_frames[0]
        for frame in kpi_frames[1:]:
            df = df.merge(frame, on=["Symbol", "fiscal_period"], how="outer")

        latest_period = df.groupby("Symbol")["fiscal_period"].transform("max")
        df = df.loc[df["fiscal_period"] == latest_period]
        return df.drop(columns=["fiscal_period"])

    # ---------- persistence ----------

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
            str(
                ROOT_PATH
                / "data"
                / "warehouse"
                / f"{FUNDAMENTALS_WAREHOUSE_NAME}.duckdb"
            )
        )
        try:
            for table, df in tables.items():  # noqa: PERF102 (df referenced by name in the SQL string below)
                con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM df")
        finally:
            con.close()
        push_warehouse(client, FUNDAMENTALS_WAREHOUSE_NAME, BUCKET_READY)


def main() -> None:
    setup_logging("process_financials")
    processor = ProcessFinancials()
    processor.save_fundamentals()


if __name__ == "__main__":
    main()
