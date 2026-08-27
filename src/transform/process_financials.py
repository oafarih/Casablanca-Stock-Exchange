import duckdb
import pandas as pd

from src.constants import BUCKET_EXTRACTED, SYMBOLS_INDUSTRY, INCOME_STATEMENT_COLUMNS, BALANCE_SHEET_COLUMNS, CASH_FLOW_COLUMNS
from src.storage.client import get_client
from src.storage.warehouse import WAREHOUSE_PATH, pull_warehouse

class ProcessFinancials:

    def __init__(self) -> None:
        WAREHOUSE_NAME = "tv_financials"
        client = get_client()
        pull_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)
        con = duckdb.connect(str(WAREHOUSE_PATH / f"{WAREHOUSE_NAME}.duckdb"), read_only=True)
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
            self.net_income
        ) = self.process_income_statement()
        (
            self.balance_sheet,
            self.total_assets,
            self.total_liabilities,
            self.total_equity
        ) = self.process_balance_sheet()
        (
            self.cash_flow_statement,
            self.cash_operating,
            self.cash_investing,
            self.cash_financing
        ) = self.process_cash_flow_statement()

    def get_financials(self, con) -> pd.DataFrame:
        long_df = con.execute(
            "SELECT Symbol, fiscal_period, metric, value FROM fact_financials_statements"
        ).df()
        wide = long_df.pivot(index=["Symbol", "fiscal_period"], columns="metric", values="value").reset_index()
        wide.columns.name = None
        return wide.sort_values(["Symbol", "fiscal_period"], ignore_index=True)

    def get_dividends(self, con) -> pd.DataFrame:
        return con.execute(
            "SELECT Symbol, dividend_ex_date, dividend_payment_date, dividend_type, dividend_amount "
            "FROM fact_financials_dividends ORDER BY Symbol, dividend_ex_date"
        ).df()

    # ---------- industry-specific column selection ----------

    def _select_by_industry(self, columns_by_industry: dict) -> pd.DataFrame:
        frames = [
            self.df.loc[self.df["Industry"] == industry, ["Symbol", "fiscal_period"] + cols]
            for industry, cols in columns_by_industry.items()
        ]
        return pd.concat(frames, ignore_index=True)

    def process_income_statement(self):
        statement = self._select_by_industry({k: v["statement"] for k, v in INCOME_STATEMENT_COLUMNS.items()})
        total_revenue = self._select_by_industry({k: v["total_revenue"] for k, v in INCOME_STATEMENT_COLUMNS.items()})
        oper_income = self._select_by_industry({k: v["oper_income"] for k, v in INCOME_STATEMENT_COLUMNS.items()})
        net_income = self._select_by_industry({k: v["net_income"] for k, v in INCOME_STATEMENT_COLUMNS.items()})
        return statement, total_revenue, oper_income, net_income

    def process_balance_sheet(self):
        statement = self._select_by_industry({k: v["statement"] for k, v in BALANCE_SHEET_COLUMNS.items()})
        total_assets = self._select_by_industry({k: v["total_assets"] for k, v in BALANCE_SHEET_COLUMNS.items()})
        total_liabilities = self._select_by_industry({k: v["total_liabilities"] for k, v in BALANCE_SHEET_COLUMNS.items()})
        total_equity = self._select_by_industry({k: v["total_equity"] for k, v in BALANCE_SHEET_COLUMNS.items()})
        return statement, total_assets, total_liabilities, total_equity

    def process_cash_flow_statement(self):
        statement = self._select_by_industry({k: v["statement"] for k, v in CASH_FLOW_COLUMNS.items()})
        cash_operating = self._select_by_industry({k: v["cash_operating"] for k, v in CASH_FLOW_COLUMNS.items()})
        cash_investing = self._select_by_industry({k: v["cash_investing"] for k, v in CASH_FLOW_COLUMNS.items()})
        cash_financing = self._select_by_industry({k: v["cash_financing"] for k, v in CASH_FLOW_COLUMNS.items()})

        statement = statement.copy()
        statement["cash_flow"] = (
            statement["cash_f_operating_activities"]
            + statement["cash_f_investing_activities"]
            + statement["cash_f_financing_activities"]
        )

        return statement, cash_operating, cash_investing, cash_financing

    # ---------- KPIs ----------

    def get_oper_margin(self):
        kpi = self.income_statement["oper_income"] / self.income_statement["total_revenue"]
        return self.income_statement[["Symbol", "fiscal_period"]].assign(oper_margin=kpi)

    def get_net_margin(self):
        kpi = self.income_statement["net_income"] / self.income_statement["total_revenue"]
        return self.income_statement[["Symbol", "fiscal_period"]].assign(net_margin=kpi)

    def get_return_on_equity(self):
        merged = self.income_statement.merge(
            self.balance_sheet[["Symbol", "fiscal_period", "total_equity"]],
            on=["Symbol", "fiscal_period"]
        )
        kpi = merged["net_income"] / merged["total_equity"]
        return merged[["Symbol", "fiscal_period"]].assign(roe=kpi)

    def get_return_on_assets(self):
        merged = self.income_statement.merge(
            self.balance_sheet[["Symbol", "fiscal_period", "total_assets"]],
            on=["Symbol", "fiscal_period"]
        )
        kpi = merged["net_income"] / merged["total_assets"]
        return merged[["Symbol", "fiscal_period"]].assign(roa=kpi)

    def get_earnings_per_share(self):
        merged = self.income_statement.merge(
            self.df[["Symbol", "fiscal_period", "total_shares_outstanding"]],
            on=["Symbol", "fiscal_period"]
        )
        kpi = merged["net_income"] / merged["total_shares_outstanding"]
        return merged[["Symbol", "fiscal_period"]].assign(eps=kpi)
