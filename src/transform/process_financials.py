import pandas as pd

from src.constants import DATA_PATH

SYMBOLS_INDUSTRY = {
    "ATW": "Banking", "BOA": "Banking", "BCP": "Banking",
    "CIH": "Banking", "BCI": "Banking", "CDM": "Banking",
    "CFG": "Banking", "SLF": "Banking", "EQD": "Banking",
    "SAH": "Insurance", "WAA": "Insurance",
    "ATL": "Insurance", "AFM": "Insurance",
    "ADI": "Real_Estate", "ADH": "Real_Estate", "RDS": "Real_Estate",
    "ARD": "Real_Estate", "BAL": "Real_Estate", "IMO": "Real_Estate",
    "CAP": "Real_Estate", "MAB": "Real_Estate", "MLE": "Real_Estate",
    "IAM": "Other", "MSA": "Other", "TQM": "Other", "CMG": "Other", "RIS": "Other",
    "DHO": "Other", "ZDJ": "Other", "CTM": "Other", "STR": "Other", "MDP": "Other",
    "AFI": "Other", "ALM": "Other", "CMA": "Other", "COL": "Other", "JET": "Other",
    "LHM": "Other", "GTM": "Other", "TGC": "Other", "SID": "Other", "MNG": "Other",
    "CMT": "Other", "SMI": "Other", "REB": "Other", "CRS": "Other", "CSR": "Other",
    "DRI": "Other", "LES": "Other", "MUT": "Other", "UMR": "Other", "GAZ": "Other",
    "TMA": "Other", "LBV": "Other", "SNA": "Other", "SRM": "Other", "FBR": "Other",
    "NKL": "Other", "NEJ": "Other", "ATH": "Other", "AKT": "Other", "VCN": "Other",
    "SOT": "Other", "PRO": "Other", "SBM": "Other", "OUL": "Other", "DWY": "Other",
    "DYT": "Other", "HPS": "Other", "INV": "Other", "IBC": "Other", "MIC": "Other",
    "S2M": "Other", "M2M": "Other", "SNP": "Other", "MOX": "Other", "AGM": "Other"
}

class ProcessFinancials:
    
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.industry = SYMBOLS_INDUSTRY.get(symbol, "Other")
        self.dividends = self.get_dividends()
        self.df = self.get_financials()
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
    
    def get_financials(self) -> pd.DataFrame:
        return pd.read_csv(DATA_PATH / "extracted" / "financials" / "statements" / f"{self.symbol}.csv")
    
    def get_dividends(self) -> pd.DataFrame:
        return pd.read_csv(DATA_PATH / "extracted" / "financials" / "dividends" / f"{self.symbol}.csv")
    
    def process_income_statement(self):
        
        if self.industry == "Banking":
            statement = self.df[[
                "fiscal_period",
                "total_revenue",
                "oper_income",
                "net_income"
            ]]
            total_revenue = self.df[[
                "fiscal_period",
                "interest_income",
                "non_interest_income"
            ]]
            oper_income = self.df[[
                "fiscal_period",
                "total_revenue",
                "interest_expense",
                "non_interest_expense",
                "loan_loss_provision"
            ]]
            net_income = self.df[[
                "fiscal_period",
                "oper_income",
                "non_oper_income",
                "unusual_expense_inc",
                "income_tax",
                "discontinued_operations",
                "equity_in_earnings",
                "minority_interest_exp",
                "after_tax_other_income"
            ]]
        
        elif self.industry == "Insurance":
            statement = self.df[[
                "fiscal_period",
                "total_revenue",
                "oper_income",
                "net_income"
            ]]
            total_revenue = self.df[[
                "fiscal_period",
                "interest_income",
                "premiums_earned",
                "total_investment_income",
                "realized_gains",
                "operating_income_other"
            ]]
            oper_income = self.df[[
                "fiscal_period",
                "total_revenue",
                "losses_claims_n_reserves",
                "sell_gen_admin_exp_total",
                "other_oper_expense_total"
            ]]
            net_income = self.df[[
                "fiscal_period",
                "oper_income",
                "total_non_oper_income",
                "income_tax",
                "discontinued_operations",
                "equity_in_earnings",
                "minority_interest_exp",
                "after_tax_other_income"
            ]]
        
        elif self.industry == "Real_Estate":
            statement = self.df[[
                "fiscal_period",
                "total_revenue",
                "oper_income",
                "net_income",
                "ebitda"
            ]]
            total_revenue = self.df[[
                "fiscal_period",
                "rental_income",
                "investment_income",
                "interest_income",
                "operating_income_other",
                "trading_account_income",
                "foreign_exchange_income",
                "trust_income"
            ]]
            oper_income = self.df[[
                "fiscal_period",
                "total_revenue",
                "loan_loss_provision",
                "sell_gen_admin_exp_total",
                "cost_of_goods",
                "other_oper_expense_total"
            ]]
            net_income = self.df[[
                "fiscal_period",
                "oper_income",
                "non_oper_income",
                "interest_expense",
                "unusual_expense_inc",
                "income_tax",
                "equity_in_earnings",
                "minority_interest_exp",
                "after_tax_other_income"
            ]]
        
        else:
            statement = self.df[[
                "fiscal_period",
                "total_revenue",
                "oper_income",
                "net_income",
                "ebitda"
            ]]
            total_revenue = self.df[[
                "fiscal_period",
                "total_revenue"
            ]]
            oper_income = self.df[[
                "fiscal_period",
                "total_revenue",
                "dep_amort_exp_income_s",
                "cost_of_goods_excl_dep_amort",
                "sell_gen_admin_exp_other",
                "other_oper_expense_total"
            ]]
            net_income = self.df[[
                "fiscal_period",
                "oper_income",
                "total_non_oper_income",
                "income_tax",
                "discontinued_operations",
                "equity_in_earnings",
                "minority_interest_exp",
                "after_tax_other_income"
            ]]

        return statement, total_revenue, oper_income, net_income

    def process_balance_sheet(self):
        
        if self.industry == "Banking":
            statement = self.df[[
                "fiscal_period",
                "total_assets",
                "total_liabilities",
                "total_equity",
                "tier1_capital",
                "risk_weighted_assets",
                "nonperf_loans"
            ]]
            total_assets = self.df[[
                "fiscal_period",
                "cash_n_due_f_banks",
                "total_investments_banks",
                "loans_net",
                "investments_in_unconcsolidate",
                "customer_liab_on_acceptances",
                "real_estate_assets",
                "ppe_total_net",
                "interest_receivables",
                "deferred_tax_assests",
                "other_assets_incl_intang"
            ]]
            total_liabilities = self.df[[
                "fiscal_period",
                "total_deposits",
                "total_debt",
                "provision_f_risks",
                "deferred_tax_liabilities",
                "deferred_income_non_current",
                "other_liabilities_total"
            ]]
            total_equity = self.df[[
                "fiscal_period",
                "shrhldrs_equity",
                "minority_interest"
            ]]
        
        elif self.industry == "Insurance":
            statement = self.df[[
                "fiscal_period",
                "total_assets",
                "total_liabilities",
                "total_equity",
                "net_debt"
            ]]
            total_assets = self.df[[
                "fiscal_period",
                "cash_n_equivalents",
                "total_investments_banks",
                "premium_balance_receivables",
                "ppe_total_net",
                "investments_in_unconcsolidate",
                "deferred_tax_assests",
                "intangibles_net",
                "deferred_charges",
                "separate_variable_account",
                "long_term_other_assets_total"
            ]]
            total_liabilities = self.df[[
                "fiscal_period",
                "insurance_policy_liabilities",
                "long_term_debt",
                "short_term_debt",
                "provision_f_risks",
                "deferred_tax_liabilities",
                "deferred_income_non_current",
                "other_liabilities_total"
            ]]
            total_equity = self.df[[
                "fiscal_period",
                "shrhldrs_equity",
                "minority_interest"
            ]]

        elif self.industry == "Real_Estate":
            statement = self.df[[
                "fiscal_period",
                "total_assets",
                "total_liabilities",
                "total_equity",
                "net_debt"
            ]]
            total_assets = self.df[[
                "fiscal_period",
                "long_term_other_assets_total",
                "intangibles_net",
                "deferred_tax_assests",
                "ppe_total_net",
                "investments_in_unconcsolidate",
                "total_investments_banks",
                "total_receivables_net",
                "cash_n_short_term_invest"
            ]]
            total_liabilities = self.df[[
                "fiscal_period",
                "other_liabilities_total",
                "deferred_income_non_current",
                "deferred_tax_liabilities",
                "provision_f_risks",
                "total_debt",
                "total_deposits"
            ]]
            total_equity = self.df[[
                "fiscal_period",
                "shrhldrs_equity",
                "minority_interest"
            ]]
        
        else:
            statement = self.df[[
                "fiscal_period",
                "total_assets",
                "total_liabilities",
                "total_equity",
                "net_debt"
            ]]
            total_assets = self.df[[
                "fiscal_period",
                "cash_n_short_term_invest",
                "total_receivables_net",
                "total_inventory",
                "prepaid_expenses",
                "other_current_assets_total",
                "long_term_investments",
                "ppe_total_net",
                "deferred_tax_assests",
                "intangibles_net",
                "deferred_charges",
                "long_term_other_assets_total"
            ]]
            total_liabilities = self.df[[
                "fiscal_period",
                "short_term_debt",
                "accounts_payable",
                "income_tax_payable",
                "dividends_payable",
                "accrued_payroll",
                "deferred_income_current",
                "other_current_liabilities",
                "long_term_debt",
                "provision_f_risks",
                "deferred_tax_liabilities",
                "deferred_income_non_current",
                "other_liabilities_total"
            ]]
            total_equity = self.df[[
                "fiscal_period",
                "shrhldrs_equity",
                "minority_interest"
            ]]

        return statement, total_assets, total_liabilities, total_equity
    
    def process_cash_flow_statement(self):

        if self.industry == "Banking":
            statement = self.df[[
                "fiscal_period",
                "cash_f_operating_activities",
                "cash_f_investing_activities",
                "cash_f_financing_activities",
                "free_cash_flow"
            ]]
            cash_operating = self.df[[
                "fiscal_period",
                "funds_f_operations",
                "changes_in_working_capital"
            ]]
            cash_investing = self.df[[
                "fiscal_period",
                "capital_expenditures",
                "purchase_sale_investments",
                "proceeds_f_loans",
                "purchase_sale_business",
                "fed_home_advance_increase",
                "other_investing_cash_flow_items_total"
            ]]
            cash_financing = self.df[[
                "fiscal_period",
                "change_in_deposits",
                "issuance_of_stock_net",
                "issuance_of_debt_net",
                "total_cash_dividends_paid",
                "other_financing_cash_flow_items_total"
            ]]

        elif self.industry == "Insurance":
            statement = self.df[[
                "fiscal_period",
                "cash_f_operating_activities",
                "cash_f_investing_activities",
                "cash_f_financing_activities",
                "free_cash_flow"
            ]]
            cash_operating = self.df[[
                "fiscal_period",
                "funds_f_operations",
                "changes_in_working_capital"
            ]]
            cash_investing = self.df[[
                "fiscal_period",
                "capital_expenditures",
                "purchase_sale_investments",
                "purchase_sale_business",
                "other_investing_cash_flow_items_total"
            ]]
            cash_financing = self.df[[
                "fiscal_period",
                "issuance_of_stock_net",
                "issuance_of_debt_net",
                "total_cash_dividends_paid",
                "other_financing_cash_flow_items_total"
            ]]

        elif self.industry == "Real_Estate":
            statement = self.df[[
                "fiscal_period",
                "cash_f_operating_activities",
                "cash_f_investing_activities",
                "cash_f_financing_activities",
                "free_cash_flow"
            ]]
            cash_operating = self.df[[
                "fiscal_period",
                "funds_f_operations",
                "changes_in_working_capital"
            ]]
            cash_investing = self.df[[
                "fiscal_period",
                "capital_expenditures",
                "purchase_sale_investments",
                "purchase_sale_business",
                "proceeds_f_loans",
                "other_investing_cash_flow_items_total"
            ]]
            cash_financing = self.df[[
                "fiscal_period",
                "issuance_of_stock_net",
                "issuance_of_debt_net",
                "change_in_deposits",
                "total_cash_dividends_paid",
                "other_financing_cash_flow_items_total"
            ]]

        else:
            statement = self.df[[
                "fiscal_period",
                "cash_f_operating_activities",
                "cash_f_investing_activities",
                "cash_f_financing_activities",
                "free_cash_flow"
            ]]
            cash_operating = self.df[[
                "fiscal_period",
                "funds_f_operations",
                "changes_in_working_capital"
            ]]
            cash_investing = self.df[[
                "fiscal_period",
                "capital_expenditures",
                "purchase_sale_investments",
                "purchase_sale_business",
                "other_investing_cash_flow_items_total"
            ]]
            cash_financing = self.df[[
                "fiscal_period",
                "issuance_of_stock_net",
                "issuance_of_debt_net",
                "total_cash_dividends_paid",
                "other_financing_cash_flow_items_total"
            ]]
        
        statement["cash_flow"] = (
            statement["cash_f_operating_activities"]
            + statement["cash_f_investing_activities"]
            + statement["cash_f_financing_activities"]
        )
        
        return statement, cash_operating, cash_investing, cash_financing
    
    def get_oper_margin(self):
        kpi = self.income_statement["oper_income"] / self.income_statement["total_revenue"]
        data = pd.concat([self.income_statement["fiscal_period"], kpi.rename("oper_margin")], axis=1)
        return data

    def get_net_margin(self):
        kpi = self.income_statement["net_income"] / self.income_statement["total_revenue"]
        data = pd.concat([self.income_statement["fiscal_period"], kpi.rename("net_margin")], axis=1)
        return data

    def get_return_on_equity(self):
        kpi = self.income_statement["net_income"] / self.balance_sheet["total_equity"]
        data = pd.concat([self.income_statement["fiscal_period"], kpi.rename("roe")], axis=1)
        return data

    def get_return_on_assets(self):
        kpi = self.income_statement["net_income"] / self.balance_sheet["total_assets"]
        data = pd.concat([self.income_statement["fiscal_period"], kpi.rename("roa")], axis=1)
        return data

    def get_earnings_per_share(self):
        kpi = self.income_statement["net_income"] / self.df["total_shares_outstanding"]
        data = pd.concat([self.income_statement["fiscal_period"], kpi.rename("eps")], axis=1)
        return data
