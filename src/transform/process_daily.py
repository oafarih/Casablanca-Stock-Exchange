import pandas as pd

from src.constants import DATA_PATH

class ProcessPrices:

    def __init__(self) -> None:
        self.df_info = pd.read_csv(DATA_PATH / "raw" / "ohlcv" / "info.csv")
        self.df_prices = self.get_tables("asset_ohlc")
        self.df_transactions = self.get_tables("asset_transactions")

    def get_tables(self, name: str) -> pd.DataFrame:
        extracted_path = DATA_PATH / "extracted" / "daily"
        tables = []
        for report in extracted_path.glob("*report"):
            tables.append(pd.read_csv(report / f"{name}.csv"))
        return pd.concat(tables, ignore_index=True)

    def get_ohlcv(self) -> pd.DataFrame:
        self.df_prices["Date"] = pd.to_datetime(self.df_prices["Date"])
        self.df_transactions["Date"] = pd.to_datetime(self.df_transactions["Date"])
        
        self.df_prices = self.df_prices.merge(
            self.df_info[["Asset", "Symbol", "Sector"]],
            on="Asset",
            how="left"
        ).dropna(subset=["Close"])

        self.df_transactions = self.df_transactions.merge(
            self.df_info[["Asset", "Symbol", "Sector", "Sector_Abbreviation"]],
            on="Asset",
            how="left"
        ).dropna(subset=["Quantity"])

        df_transactions_agg = self.df_transactions.groupby(
            ["Asset", "Date"]
        ).agg({
            "Quantity": "sum",
            "Quantity_MAD": "sum",
            "Number_of_Contracts": "sum",
            "Asset": "count"
        }).rename(columns={
            "Quantity": "Volume",
            "Quantity_MAD": "MAD",
            "Number_of_Contracts": "Transactions",
            "Asset": "Price_Discoveries"
        }).reset_index()

        df = self.df_prices.merge(df_transactions_agg, on=["Asset", "Date"], how="left")
        df["Volume"] = df["Volume"].fillna(0).astype(int)
        df["MAD"] = df["MAD"].fillna(0).astype(int)
        df["Transactions"] = df["Transactions"].fillna(0).astype(int)
        df["Price_Discoveries"] = df["Price_Discoveries"].fillna(0).astype(int)
        df["Date"] = pd.to_datetime(df["Date"])
        
        df = df[[
            "Asset", "Symbol", "Sector", "Sector_Abbreviation",
            "Date", "Par_Value", "Number_of_Shares",
            "Open", "High", "Low", "Close", "Volume",
            "MAD", "Transactions", "Price_Discoveries"
        ]].sort_values("Date", ignore_index=True)
        
        current_par_value = df.loc[
            df["Date"] == df["Date"].max(),
            ["Asset", "Par_Value"]
        ].rename(columns={"Par_Value": "Current_Par_Value"})
        df = df.merge(current_par_value, on="Asset", how="left")
        
        for col in ["Open", "High", "Low", "Close"]:
            df[col] = (df[col] / df["Par_Value"]) * df["Current_Par_Value"]
        df["Volume"] = (df["Volume"] * df["Par_Value"]) / df["Current_Par_Value"]
        df["Number_of_Shares"] = (df["Number_of_Shares"] * df["Par_Value"]) / df["Current_Par_Value"]

        df["Market_Capitalization"] = df["Number_of_Shares"] * df["Close"]
        df["Turnover_Ratio"] = df["MAD"] / df["Market_Capitalization"]
        df["Pct_Change"] = df.groupby("Asset")["Close"].pct_change().fillna(0)

        df = df.merge(
            df.groupby("Date", as_index=False)["Market_Capitalization"].sum().rename(
                columns={"Market_Capitalization": "Total_Market_Cap"}
            ), on="Date", how="left"
        )
        df["Market_Cap_Dominance"] = df["Market_Capitalization"] / df["Total_Market_Cap"]

        df = df.merge(
            df.groupby("Date", as_index=False)["MAD"].sum().rename(
                columns={"MAD": "Total_MAD"}
            ), on="Date", how="left"
        )
        df["Volume_Dominance"] = df["MAD"] / df["Total_MAD"]

        df = df.drop(columns=["Current_Par_Value", "Par_Value", "Total_Market_Cap", "Total_MAD"])
        return df.sort_values(["Date", "Asset"], ignore_index=True)
