import pandas as pd
import numpy as np
import pdfplumber

from src.constants import Path, ROOT_PATH, ASSETS, INDEXES, SECTORS, SEGMENTS, TABLE_TITLES_MONTHLY

def get_tables_and_text(pdf_path: Path) -> tuple[dict[int, list[pd.DataFrame]], dict[int, str]]:
    tables: dict[int, list[pd.DataFrame]] = {}
    text:   dict[int, str]                = {}
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            page_tables = page.extract_tables()
            text[i] = page.extract_text() or ""
            if not page_tables:
                continue
            dfs: list[pd.DataFrame] = []
            for table in page_tables:
                df = pd.DataFrame(table[1:], columns=table[0])
                if len(df) > 1:
                    df = df.dropna(axis=1, how="all")
                    dfs.append(df)
            if dfs:
                tables[i] = dfs
    return tables, text

def get_table_pages(content: dict[int, str], titles: dict[str, list[str]]) -> dict[str, list[int]]:
    table_pages: dict[str, list[int]] = {}
    for page_num, page_content in content.items():
        norm_content = page_content.lower().replace(" ", "").replace("-", "")
        for table_name in titles.keys():
            table_titles = titles[table_name]
            if table_name not in table_pages.keys():
                table_pages[table_name] = []
            for title in table_titles:
                norm_title = title.lower().replace(" ", "").replace("-", "")
                if norm_title in norm_content:
                    table_pages[table_name].append(page_num)
                    break
    return table_pages

def check_columns(df: pd.DataFrame, column_name: str) -> pd.DataFrame:
    if df.columns[0] != column_name:
        df.columns = df[df.iloc[:, 0] == column_name].values[0]
        df = df.iloc[df[df[column_name] == column_name].index[0] + 1:]
        df = df.reset_index(drop=True)
    return df

def clean_numeric_series(
        series: pd.Series,
        dash_replacement=None,
        empty_to_nan: bool = False,
    ) -> pd.Series:
    cleaned = series.str.replace(" ", "", regex=False).str.replace(",", ".", regex=False)
    if empty_to_nan:
        cleaned = cleaned.replace("", np.nan)
    if dash_replacement is not None:
        cleaned = cleaned.replace("-", dash_replacement)
    return pd.to_numeric(cleaned, errors='coerce') 

def process_masi_prices(table: pd.DataFrame) -> pd.DataFrame:
    df = table.copy()
    df = check_columns(df, "Date")
    df = df.loc[:, ["Date", "Valeur"]]
    df["Date"] = pd.to_datetime(df["Date"], dayfirst=True)
    df["Valeur"] = clean_numeric_series(df["Valeur"])
    df = df.rename(columns={"Valeur": "Close"})
    return df

def process_index_ohlc(table: pd.DataFrame) -> pd.DataFrame:
    df = table.copy()
    df = check_columns(df, "Indice")
    df = df.iloc[:, :-3]
    df.columns = [
        "Index",
        "Open",
        "Close",
        "Low",
        "High"
    ]
    df["Index"] = df["Index"].str.upper()
    df = df.loc[df["Index"].isin(INDEXES)]
    for col in df.columns:
        if col != "Index":
            df[col] = clean_numeric_series(df[col], empty_to_nan=True)
    return df

def process_sector_volume(table: pd.DataFrame) -> pd.DataFrame:
    df = table.copy()
    df = check_columns(df, "Secteur")
    df.columns = [
        "Sector",
        "Number_of_Assets",
        "Central_MAD",
        "Central_Shares",
        "Block_MAD",
        "Block_Shares",
        "Market_Capitalization",
    ]
    df = df.loc[df["Sector"].isin(SECTORS)]
    for col in df.columns:
        if col != "Sector":
            df[col] = clean_numeric_series(df[col], dash_replacement="0")
    return df

def process_segment_volume(table: pd.DataFrame) -> pd.DataFrame:
    df = table.copy()
    df = check_columns(df, "Compartiment")
    df.columns = [
        "Segment",
        "Number_of_Assets",
        "Central_MAD",
        "Central_Shares",
        "Blockt_MAD",
        "Block_Shares",
        "Market_Capitalization",
    ]
    df = df.loc[df["Segment"].isin(SEGMENTS)]
    for col in df.columns:
        if col != "Segment":
            df[col] = clean_numeric_series(df[col], dash_replacement="0")
    return df

def process_asset_capitalization(tables: list[pd.DataFrame]) -> pd.DataFrame:
    df = pd.concat(
        [
            check_columns(table, "Secteur / Instrument")
            .dropna(subset=["Secteur / Instrument"])
            .dropna(axis=1, how="all")
            for table in tables
        ]
    ).drop_duplicates(ignore_index=True)

    sector_col = []
    instrument_col = []
    current_sector = None
    for val in df["Secteur / Instrument"]:
        if val in SECTORS:
            current_sector = val
            sector_col.append(val)
            instrument_col.append(None)
        else:
            sector_col.append(current_sector)
            instrument_col.append(val)
    df.insert(0, "Sector", sector_col)
    df.insert(1, "Instrument", instrument_col)
    df = (
        df.loc[df["Instrument"].isin(ASSETS.values())]
        .drop(columns=["Secteur / Instrument", "Dernier cours en\nMAD"])
        .reset_index(drop=True)
    )
    df.columns = [
        "Sector",
        "Asset",
        "Number_of_Shares",
        "Market_Capitalization",
    ]
    for col in df.columns:
        if col not in ["Sector", "Asset"]:
            df[col] = clean_numeric_series(df[col], dash_replacement="0")
    return df

def process_asset_central_mkt(tables: list[pd.DataFrame]) -> pd.DataFrame:
    dfs = []
    for t in tables:
        table = t.copy()
        table = check_columns(table, "Classe / Instrument")
        table = table.iloc[1:].dropna(axis=1, how="all")
        dfs.append(table)

    df = pd.concat(dfs).drop_duplicates(ignore_index=True)
    df = df[df["Classe / Instrument"].isin(ASSETS.values())]
    df = df.iloc[:, :-3]
    df.columns = ["Asset", "Transactions_Shares", "Transactions_MAD", "Transactions_Count"]
    for col in df.columns:
        if col != "Asset":
            df[col] = clean_numeric_series(df[col])
    return df

def process_asset_block_mkt(table: pd.DataFrame) -> pd.DataFrame:
    df = table.copy()
    df = check_columns(df, "Classe / Instrument").dropna(axis=1, how="all")
    df = df[df["Classe / Instrument"].isin(ASSETS.values())]
    df.columns = ["Asset", "Transactions_Shares", "Transactions_Count", "Transactions_MAD"]
    for col in df.columns:
        if col != "Asset":
            df[col] = clean_numeric_series(df[col])
    return df

def extract_one_pdf(pdf_path: Path) -> None:
    tables, text = get_tables_and_text(pdf_path)
    tables_page = get_table_pages(text, TABLE_TITLES_MONTHLY)

    table_masi = tables[tables_page["MASI_PRICE"][0]][0]
    table_masi20 = tables[tables_page["MASI_PRICE"][0]][1]
    table_index_ohlc = tables[tables_page["INDEX_OHLC"][0]][0]
    table_sector_volume = tables[tables_page["SECTOR_VOLUME"][0]][0]
    table_segment_volume = tables[tables_page["SEGMENT_VOLUME"][0]][0]
    tables_assets_volume = [tables[p][0] for p in tables_page["ASSET_CAPITALIZATION"]]
    tables_assets_central_mkt_mtd = [tables[p][0] for p in tables_page["ASSET_CENTRAL_MKT_VOLUME"]]
    table_assets_block_mkt_mtd = tables[tables_page["ASSET_BLOCK_MKT_VOLUME"][0]][0]

    data = {
        "masi_price": process_masi_prices(table_masi),
        "masi20_price": process_masi_prices(table_masi20),
        "index_ohlc": process_index_ohlc(table_index_ohlc),
        "sector_volume": process_sector_volume(table_sector_volume),
        "segment_volume": process_segment_volume(table_segment_volume),
        "asset_capitalization": process_asset_capitalization(tables_assets_volume),
        "asset_central_volume": process_asset_central_mkt(tables_assets_central_mkt_mtd),
        "asset_block_volume": process_asset_block_mkt(table_assets_block_mkt_mtd),
    }

    out_dir = ROOT_PATH / "data" / "extracted" / "monthly" / pdf_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    for filename, df in data.items():
        df.to_csv(out_dir / f"{filename}.csv", index=False)

def main() -> None:
    raw_dir = ROOT_PATH / "data" / "raw" / "monthly"
    extracted_dir = ROOT_PATH / "data" / "extracted" / "monthly"

    if not raw_dir.is_dir():
        return

    extracted_dir.mkdir(parents=True, exist_ok=True)
    for pdf_path in sorted(raw_dir.glob("*.pdf")):
        out_dir = extracted_dir / pdf_path.stem
        if out_dir.exists():
            continue
        extract_one_pdf(pdf_path)

if __name__ == "__main__":
    main()
