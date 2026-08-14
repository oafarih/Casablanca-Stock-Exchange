import json
import pandas as pd

from src.constants import DATA_PATH

def extract_financials(symbol: str) -> None:    
    target_cols = [
        "total_revenue",
        "oper_income",
        "net_income",
        "total_assets",
        "total_liabilities",
        "total_equity",
        "cash_f_operating_activities",
        "cash_f_investing_activities",
        "cash_f_financing_activities",
        "free_cash_flow"
    ]

    with open(DATA_PATH / "raw" / "financials" / f"{symbol}.json", "r", encoding="utf-8") as f:
        financial_data = json.load(f)["financial_data"]

    financials = None
    for row in financial_data:
        data = row["data"].get("p", [{}])[-1]
        if type(data) == dict:
            _keys = data.get("v", {}).keys()
            if all(col+"_fy_h" in _keys for col in target_cols):
                financials = data["v"]
    
    if financials:
        financials = {k.replace("_fy_h", ""): v for k, v in financials.items() if k.endswith("_fy_h")}
        financials = {k: v for k, v in financials.items() if len(v) == len(financials["fiscal_period"])}
        financials = pd.DataFrame(financials).sort_values("fiscal_period")

        save_path = DATA_PATH / "extracted" / "financials" / "annual"
        save_path.mkdir(exist_ok=True, parents=True)
        financials.to_csv(save_path / f"{symbol}.csv", index=False)

if __name__ == "__main__":
    df_info = pd.read_csv(DATA_PATH / "raw" / "ohlcv" / "info.csv")
    symbols = df_info.loc[df_info["Type"] == "Stock", "Symbol"].to_list()
    for sym in symbols:
        extract_financials(sym)