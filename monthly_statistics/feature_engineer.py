from pathlib import Path
import pandas as pd

DATA_PATH = Path(__file__).resolve().parent / "data"

def get_tables() -> dict[str, pd.DataFrame]:
    tables = {
        "asset_capitalization": [],
        "asset_central_volume": [],
        "asset_block_volume": []
    }
    processed_path = DATA_PATH / "processed"
    for report in processed_path.glob("*report"):
        for table_name in tables.keys():
            table = pd.read_csv(report / f"{table_name}.csv")
            year, month = report.stem.split("_")[0].split("-")
            table["Year"] = year
            table["Month"] = month
            tables[table_name].append(table)
    for table_name in tables.keys():
        tables[table_name] = pd.concat(tables[table_name], ignore_index=True)
    return tables

def add_features(df_central: pd.DataFrame, df_block: pd.DataFrame, df_cap: pd.DataFrame) -> pd.DataFrame:
    df_central["Market"] = "Central"
    df_block["Market"] = "Block"
    df_vol = pd.concat([df_central, df_block]).sort_values(["Year", "Month"], ignore_index=True)

    df_vol = df_vol.astype({
        "Asset": str,
        "Transactions_Shares": float,
        "Transactions_MAD": float,
        "Transactions_Count": float,
        "Year": int,
        "Month": int,
        "Market": str
    })
    df_vol_agg = df_vol.groupby(["Asset", "Year", "Month"]).agg({
        "Transactions_Shares": "sum",
        "Transactions_MAD": "sum",
        "Transactions_Count": "sum",
    }).rename(columns={
        "Transactions_Shares": "Total_Transactions_Shares",
        "Transactions_MAD": "Total_Transactions_MAD",
        "Transactions_Count": "Total_Transactions_Count"
    }).reset_index()

    df_vol = df_vol.merge(df_vol_agg, on=["Asset", "Year", "Month"], how="left")
    df_vol["Pct_Transactions_Shares"] = df_vol["Transactions_Shares"] / df_vol["Total_Transactions_Shares"]
    df_vol["Pct_Transactions_MAD"] = df_vol["Transactions_MAD"] / df_vol["Total_Transactions_MAD"]
    df_vol["Pct_Transactions_Count"] = df_vol["Transactions_Count"] / df_vol["Total_Transactions_Count"]

    df_vol_market_pivot = df_vol.pivot_table(
        index=["Asset", "Year", "Month"],
        columns="Market",
        values=[
            "Pct_Transactions_Shares",
            "Pct_Transactions_MAD",
            "Pct_Transactions_Count"
        ],
        aggfunc="first"
    )

    df_vol_market_pivot.columns = [
        f"{market}_Mkt_{col}"
        for col, market in df_vol_market_pivot.columns
    ]

    df_vol_market_pivot = df_vol_market_pivot.reset_index()

    df_vol_total = df_vol[[
        "Asset",
        "Year",
        "Month",
        "Total_Transactions_Shares",
        "Total_Transactions_MAD",
        "Total_Transactions_Count"
    ]].drop_duplicates(ignore_index=True)

    df_vol_final = pd.merge(
        df_vol_total,
        df_vol_market_pivot,
        on=["Asset", "Year", "Month"],
        how="left"
    )

    df_vol_final = df_vol_final[[
        "Asset", "Year", "Month",
        "Total_Transactions_Shares", "Total_Transactions_MAD", "Total_Transactions_Count",
        "Central_Mkt_Pct_Transactions_Shares", "Central_Mkt_Pct_Transactions_MAD", "Central_Mkt_Pct_Transactions_Count",
        "Block_Mkt_Pct_Transactions_Shares", "Block_Mkt_Pct_Transactions_MAD", "Block_Mkt_Pct_Transactions_Count"
    ]].fillna(0)

    df_cap = df_cap.astype({
        "Sector": str,
        "Asset": str,
        "Number_of_Shares": float,
        "Market_Capitalization": float,
        "Year": int,
        "Month": int
    })

    df = df_vol_final.merge(df_cap, on=["Asset", "Year", "Month"], how="left").sort_values(["Asset", "Year", "Month"], ignore_index=True)
    df["Market_Capitalization_Pct_Change"] = df.groupby(["Asset"])["Market_Capitalization"].pct_change().fillna(0)
    df["Total_Transactions_MAD_Pct_Change"] = df.groupby(["Asset"])["Total_Transactions_MAD"].pct_change().fillna(0)
    df["Total_Transactions_Count_Pct_Change"] = df.groupby(["Asset"])["Total_Transactions_Count"].pct_change().fillna(0)

    sector_totals = df.groupby(["Sector", "Year", "Month"]).agg({
        "Total_Transactions_MAD": "sum",
        "Total_Transactions_Count": "sum",
        "Market_Capitalization": "sum",
    }).rename(columns={
        "Total_Transactions_MAD": "Sector_Total_Transactions_MAD",
        "Total_Transactions_Count": "Sector_Total_Transactions_Count",
        "Market_Capitalization": "Sector_Total_Market_Capitalization"
    }).reset_index()

    df = df.merge(
        sector_totals,
        on=["Sector", "Year", "Month"],
        how="left"
    )

    df["Sector_Pct_Transactions_MAD"] = (
        df["Total_Transactions_MAD"] / df["Sector_Total_Transactions_MAD"]
    )
    df["Sector_Pct_Transactions_Count"] = (
        df["Total_Transactions_Count"] / df["Sector_Total_Transactions_Count"]
    )
    df["Sector_Pct_Market_Capitalization"] = (
        df["Market_Capitalization"] / df["Sector_Total_Market_Capitalization"]
    )

    df = df.drop(columns=[
        "Sector_Total_Transactions_MAD",
        "Sector_Total_Transactions_Count",
        "Sector_Total_Market_Capitalization"
    ])

    market_totals = df.groupby(["Year", "Month"]).agg({
        "Total_Transactions_MAD": "sum",
        "Total_Transactions_Count": "sum",
        "Market_Capitalization": "sum",
    }).rename(columns={
        "Total_Transactions_MAD": "Market_Total_Transactions_MAD",
        "Total_Transactions_Count": "Market_Total_Transactions_Count",
        "Market_Capitalization": "Market_Total_Market_Capitalization"
    }).reset_index()

    df = df.merge(
        market_totals,
        on=["Year", "Month"],
        how="left"
    )

    df["Market_Pct_Transactions_MAD"] = (
        df["Total_Transactions_MAD"] / df["Market_Total_Transactions_MAD"]
    )
    df["Market_Pct_Transactions_Count"] = (
        df["Total_Transactions_Count"] / df["Market_Total_Transactions_Count"]
    )
    df["Market_Pct_Market_Capitalization"] = (
        df["Market_Capitalization"] / df["Market_Total_Market_Capitalization"]
    )

    df = df.drop(columns=[
        "Market_Total_Transactions_MAD",
        "Market_Total_Transactions_Count",
        "Market_Total_Market_Capitalization"
    ])

    df = df.drop(columns=["Sector"])

    return df

def add_target(ohlcv_path: str) -> pd.DataFrame:
    targets = []
    df_info = pd.read_csv(ohlcv_path / "info.csv")
    df_info = df_info.loc[df_info["Type"] == "Stock"]
    for _, (_, asset_symbol, _, asset_name) in df_info.iterrows():
        asset_ohlcv = pd.read_csv(ohlcv_path / "stock" / f"{asset_symbol}.csv")
        asset_ohlcv = asset_ohlcv.sort_values("Time").reset_index(drop=True)
        asset_ohlcv["Time"] = pd.to_datetime(asset_ohlcv["Time"])
        asset_ohlcv["Year"] = asset_ohlcv["Time"].dt.year
        asset_ohlcv["Month"] = asset_ohlcv["Time"].dt.month
        asset_target = (
            asset_ohlcv
            .groupby(["Year", "Month"])["Close"]
            .last().pct_change().reset_index()
            .rename(columns={"Close": "Pct_Return_Month"})
        )
        asset_target["Target"] = asset_target["Pct_Return_Month"].shift(-1)
        asset_target["Asset"] = asset_name
        asset_target = asset_target.dropna()
        targets.append(asset_target)
    targets = pd.concat(targets, ignore_index=True)
    return targets, df_info

def main():
    tables = get_tables()

    df_central = tables["asset_central_volume"].copy()
    df_block = tables["asset_block_volume"].copy()
    df_cap = tables["asset_capitalization"].copy()
    df_features = add_features(df_central, df_block, df_cap)

    ohlcv_path = Path(__file__).resolve().parents[1] / "historical_data" / "data"
    df_targets, df_info = add_target(ohlcv_path)

    df = df_features.merge(
        df_targets,
        on=["Asset", "Year", "Month"],
        how="left"
    ).dropna(ignore_index=True)

    ready_path = DATA_PATH / "ready"
    ready_path.mkdir(parents=True, exist_ok=True)
    for _, (_, asset_symbol, _, asset_name) in df_info.iterrows():
        asset_df = df.loc[df["Asset"] == asset_name].copy()
        asset_df = asset_df.drop(columns=["Asset"])
        asset_df.to_csv(ready_path / f"{asset_symbol}.csv", index=False)

if __name__ == "__main__":
    main()
