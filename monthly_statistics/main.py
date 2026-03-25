import os
from pathlib import Path
from typing import List, Tuple, Dict

import pdfplumber
import pandas as pd
import numpy as np

TABLES_PAGE = {
    "MASI": 8,
    "INDEX_PRICE": 9,
    "INDEX_HLC": 10,
    "SECTOR_VOLUME": 11,
    "ASSET_VOLUME": [13, 14, 15],
    "ASSET_HLC": [16, 17, 18],
    "ASSET_CENTRAL_MTD": [20, 21, 22],
    "ASSET_CENTRAL_YTD": [23, 24],
    "ASSET_INSTITUTIONAL_MTD": {31: 26, 30: 25},
    "ASSET_INSTITUTIONAL_YTD": {31: 27, 30: 26},
}
SECTORS = [
    "Agroalimentaire et Production", "Assurances", "Banques", "Bâtiment et Matériaux de Construction",
    "Boissons", "Chimie", "Distributeurs", "Electricité", "Industrie Agricole", "Industrie Pharmaceutique",
    "Ingénieries et Biens d'Equipement Industriels", "Loisirs et Hôtels", "Matériels, Logiciels et Services Informatiques",
    "Mines", "Participation et promotion immobilières", "Pétrole et Gaz", "Santé", "Services de transport",
    "Sociétés de financement et Autres Activités Financières", "Sociétés de placement immobilier",
    "Sociétés de Portefeuilles / Holdings", "Sylviculture et Papier", "Télécommunications", "Transport"
]
ASSETS = [
    "CARTIER SAADA", "COSUMAR", "DARI COUSPATE", "LESIEUR CRISTAL", "MUTANDIS SCA", "UNIMER", "AFMA",
    "AGMA", "ATLANTASANAD", "SANLAM MAROC", "WAFA ASSURANCE", "ATTIJARIWAFA BANK", "BANK OF AFRICA",
    "BCP", "BMCI", "CDM", "CFG BANK", "CIH", "AFRIC INDUSTRIES SA", "ALUMINIUM DU MAROC",
    "CIMENTS DU MAROC", "COLORADO", "JET CONTRACTORS", "LafargeHolcim Maroc", "SGTM S.A",
    "SONASID", "TGCC S.A", "OULMES", "SOCIETE DES BOISSONS DU MAROC", "MAGHREB OXYGENE",
    "SNEP", "AUTO HALL", "AUTO NEJMA", "ENNAKL", "FENIE BROSSETTE", "LABEL VIE", "REALISATIONS MECANIQUES",
    "STOKVIS NORD AFRIQUE", "TAQA MOROCCO", "CMGP GROUP", "PROMOPHARM S.A.", "SOTHEMA",
    "STROC INDUSTRIE", "RISMA", "DISTY TECHNOLOGIES", "DISWAY", "HPS", "IB MAROC.COM",
    "INVOLYS", "M2M Group", "MICRODATA", "S.M MONETIQUE", "MANAGEM", "MINIERE TOUISSIT",
    "REBAB COMPANY", "SMI", "ALLIANCES", "DOUJA PROM ADDOHA", "RESIDENCES DAR SAADA",
    "AFRIQUIA GAZ", "TOTALENERGIES MARKETING MAROC", "AKDITAL", "VICENNE", "SODEP-Marsa Maroc",
    "CASH PLUS S.A", "EQDOM", "MAGHREBAIL", "MAROC LEASING", "SALAFIN", "ARADEI CAPITAL", "BALIMA",
    "IMMORENTE INVEST", "DELTA HOLDING", "ZELLIDJA S.A", "MED PAPER", "ITISSALAT AL-MAGHRIB", "CTM"
]
FR_MONTHS_MAP = {
    "janvier": "01", "février": "02", "mars": "03",
    "avril": "04", "mai": "05", "juin": "06",
    "juillet": "07", "août": "08", "septembre": "09",
    "octobre": "10", "novembre": "11", "décembre": "12"
}
DATA_PATH = Path(__file__).resolve().parent / "data"

class ExtractTables:

    def __init__(self, year: str, month: str) -> None:
        self.year = year
        self.month = month
        self.pdf_path = DATA_PATH / "raw" / year / f"{year}_{month}.pdf"

    def get_tables(self) -> Tuple[Dict, int]:
        tables = {}
        with pdfplumber.open(self.pdf_path) as pdf:
            n_pages = len(pdf.pages)
            for i, page in enumerate(pdf.pages, start=1):
                page_tables = page.extract_tables()
                if page_tables:
                    dfs = []
                    for table in page_tables:
                        df = pd.DataFrame(table[1:], columns=table[0])
                        if len(df) > 1:
                            df = df.dropna(axis=1, how="all")
                            dfs.append(df)
                    tables[i] = dfs
        return tables, n_pages

    def check_columns(self, df: pd.DataFrame, column_name: str) -> pd.DataFrame:
        if df.columns[0] != column_name:
            df.columns = df[df.iloc[:, 0] == column_name].values[0]
            df = df.iloc[df[df[column_name] == column_name].index[0] + 1:]
            df = df.reset_index(drop=True)
        return df

    def clean_numeric_series(
            self,
            series: pd.Series,
            dash_replacement: str | float | None = None,
            empty_to_nan: bool = False,
        ) -> pd.Series:
        cleaned = series.str.replace(" ", "", regex=False).str.replace(",", ".", regex=False)
        if empty_to_nan:
            cleaned = cleaned.replace("", np.nan)
        if dash_replacement is not None:
            cleaned = cleaned.replace("-", dash_replacement)
        return cleaned.astype(float)
    
    def process_masi_prices(self, table: pd.DataFrame) -> pd.DataFrame:
        df = table.copy()
        df = self.check_columns(df, "Date")
        df = df.loc[:, ["Date", "Valeur"]]
        df["Date"] = pd.to_datetime(df["Date"], dayfirst=True)
        df["Valeur"] = self.clean_numeric_series(df["Valeur"])
        df = df.rename(columns={"Valeur": "Price_Close"})
        return df
    
    def process_index_prices(self, table: pd.DataFrame) -> pd.DataFrame:
        df = table.copy()
        df = self.check_columns(df, "Année")
        timestamps = [
            pd.to_datetime(f"{year}-{FR_MONTHS_MAP[month]}")
            for year, month in zip(
                df.columns[1:].to_list(),
                df.iloc[0, 1:].to_list()
            )
        ]
        df = df.T.reset_index(drop=True).drop(columns=0)
        df.columns = df.iloc[0].to_list()
        df = df.iloc[1:].apply(lambda x: self.clean_numeric_series(x, empty_to_nan=True), axis=0)
        df.columns = [col.upper() for col in df.columns]
        df["Date"] = timestamps
        df = df.melt(id_vars=["Date"], var_name="Index_Name", value_name="Price_Close")
        return df
    
    def process_index_hlc(self, table: pd.DataFrame) -> pd.DataFrame:
        df = table.copy()
        df = self.check_columns(df, "Indice")
        df = df.drop(columns=["Performanc\ne annuelle"])
        df.columns = [
            "Index_Name",
            "Last_Month_Close",
            "Current_Month_Close",
            "Current_Month_Low",
            "Current_Month_High",
            "Current_Year_Low",
            "Current_Year_High"
        ]
        for col in df.columns:
            if col != "Index_Name":
                df[col] = self.clean_numeric_series(df[col], empty_to_nan=True)
        df["Index_Name"] = df["Index_Name"].str.upper()
        return df
        
    def process_sector_volume(self, table: pd.DataFrame) -> pd.DataFrame:
        df = table.copy()
        df = self.check_columns(df, "Secteur")
        df = df.drop([0, len(df)-1])
        df.columns = [
            "Sector",
            "Number_of_Assets",
            "Central_Market_MAD",
            "Central_Market_Shares",
            "Institutional_Market_MAD",
            "Institutional_Market_Shares",
            "Market_Capitalization"
        ]
        for col in df.columns:
            if col != "Sector":
                df[col] = self.clean_numeric_series(df[col], dash_replacement="0")
        return df

    def process_assets_volume(self, tables: List[pd.DataFrame]) -> pd.DataFrame:
        df = pd.concat([
            self.check_columns(
                table, "Secteur / Instrument"
            ).dropna(
                subset=["Secteur / Instrument"]
            ).dropna(axis=1, how="all")
            for table in tables
        ]).drop_duplicates(ignore_index=True)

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
        df = df.loc[
            df["Instrument"].isin(ASSETS)
        ].drop(
            columns=["Secteur / Instrument"]
        ).reset_index(drop=True)
        df.columns = [
            "Sector",
            "Asset",
            "Number_of_Shares",
            "Current_Month_Close",
            "Market_Capitalization"
        ]
        for col in df.columns:
            if col not in ["Sector", "Asset"]:
                df[col] = self.clean_numeric_series(df[col], dash_replacement="0")
        return df

    def process_assets_hlc(self, tables: List[pd.DataFrame]) -> pd.DataFrame:
        dfs = []
        for t in tables:
            table = t.copy()
            table = self.check_columns(table, "Classe / Instrument")
            
            sector_col = []
            instrument_col = []
            current_sector = None
            for val in table["Classe / Instrument"]:
                if val in SECTORS:
                    current_sector = val
                    sector_col.append(val)
                    instrument_col.append(None)
                else:
                    sector_col.append(current_sector)
                    instrument_col.append(val)

            table.insert(0, "Sector", sector_col)
            table.insert(1, "Instrument", instrument_col)
            table = table.loc[
                table["Instrument"].isin(ASSETS)
            ].drop(
                columns=["Classe / Instrument"]
            ).iloc[1:].dropna(axis=1, how="all")
            dfs.append(table)
        df = pd.concat(dfs).drop_duplicates(ignore_index=True)
        df = df.iloc[:, :-2]
        df.columns = [
            "Sector",
            "Asset",
            "Current_Month_High",
            "Current_Month_Low",
            "Current_Year_High",
            "Current_Year_Low",
            "Last_Year_Close",
            "Last_Month_Close",
        ]
        for col in df.columns:
            if col not in ["Sector", "Asset"]:
                df[col] = self.clean_numeric_series(df[col], dash_replacement=np.nan)
        for col in ["Current_Month_High", "Current_Month_Low", "Current_Year_High", "Current_Year_Low"]:
            df[col] = df[col].fillna(df["Last_Year_Close"])
        return df
        
    def process_assets_central_mkt(self, tables: List[pd.DataFrame]) -> pd.DataFrame:
        dfs = []
        for t in tables:
            table = t.copy()
            table = self.check_columns(table, "Classe / Instrument")
            table = table.iloc[1:].dropna(axis=1, how="all")
            dfs.append(table)
        
        df = pd.concat(dfs).drop_duplicates(ignore_index=True)
        df = df[df["Classe / Instrument"].isin(ASSETS)]
        df = df.iloc[:, :-3]
        df.columns = [
            "Asset",
            "Transactions_Shares",
            "Transactions_MAD",
            "Transactions_Count"
        ]
        for col in df.columns:
            if col != "Asset":
                df[col] = self.clean_numeric_series(df[col])
        return df
    
    def process_assets_institutional_mkt(self, table: pd.DataFrame) -> pd.DataFrame:
        df = table.copy()
        df = self.check_columns(df, "Classe / Instrument").dropna(axis=1, how="all")
        df = df[df["Classe / Instrument"].isin(ASSETS)]
        df.columns = [
            "Asset",
            "Transactions_Shares",
            "Transactions_Count",
            "Transactions_MAD"
        ]
        for col in df.columns:
            if col != "Asset":
                df[col] = self.clean_numeric_series(df[col])
        return df
    
    def run(self) -> None:
        tables, n_pages = self.get_tables()

        table_masi = tables[TABLES_PAGE["MASI"]][0]
        table_masi20 = tables[TABLES_PAGE["MASI"]][1]
        table_index_prices = tables[TABLES_PAGE["INDEX_PRICE"]][0]
        table_index_hlc = tables[TABLES_PAGE["INDEX_HLC"]][0]
        table_sector_volume = tables[TABLES_PAGE["SECTOR_VOLUME"]][0]
        tables_assets_volume = [tables[p][0] for p in TABLES_PAGE["ASSET_VOLUME"]]
        tables_assets_hlc = [tables[p][0] for p in TABLES_PAGE["ASSET_HLC"]]
        tables_assets_central_mkt_mtd = [tables[p][0] for p in TABLES_PAGE["ASSET_CENTRAL_MTD"]]
        tables_assets_central_mkt_ytd = [tables[p][0] for p in TABLES_PAGE["ASSET_CENTRAL_YTD"]]
        table_assets_institutional_mkt_mtd = tables[TABLES_PAGE["ASSET_INSTITUTIONAL_MTD"][n_pages]][0]
        table_assets_institutional_mkt_ytd = tables[TABLES_PAGE["ASSET_INSTITUTIONAL_YTD"][n_pages]][0]

        df_masi = self.process_masi_prices(table_masi)
        df_masi20 = self.process_masi_prices(table_masi20)
        df_index_prices = self.process_index_prices(table_index_prices)
        df_index_hlc = self.process_index_hlc(table_index_hlc)
        df_sector_volume = self.process_sector_volume(table_sector_volume)
        df_assets_volume = self.process_assets_volume(tables_assets_volume)
        df_assets_hlc = self.process_assets_hlc(tables_assets_hlc)
        df_assets_central_mkt_mtd = self.process_assets_central_mkt(tables_assets_central_mkt_mtd)
        df_assets_central_mkt_ytd = self.process_assets_central_mkt(tables_assets_central_mkt_ytd)
        df_assets_institutional_mkt_mtd = self.process_assets_institutional_mkt(table_assets_institutional_mkt_mtd)
        df_assets_institutional_mkt_ytd = self.process_assets_institutional_mkt(table_assets_institutional_mkt_ytd)

        data = {
            "masi": df_masi,
            "masi20": df_masi20,
            "index_prices": df_index_prices,
            "index_hlc": df_index_hlc,
            "sector_volume": df_sector_volume,
            "assets_volume": df_assets_volume,
            "assets_hlc": df_assets_hlc,
            "assets_central_market_mtd": df_assets_central_mkt_mtd,
            "assets_central_market_ytd": df_assets_central_mkt_ytd,
            "assets_institutional_market_mtd": df_assets_institutional_mkt_mtd,
            "assets_institutional_market_ytd": df_assets_institutional_mkt_ytd,
        }

        output_dir = DATA_PATH / "processed" / self.year / self.month
        output_dir.mkdir(parents=True, exist_ok=True)

        for filename, df in data.items():
            df.to_csv(output_dir / f"{filename}.csv", index=False)

if __name__ == "__main__":
    YEARS = ["2023", "2024", "2025", "2026"]
    MONTHS = [
        "01", "02", "03", "04", "05", "06",
        "07", "08", "09", "10", "11", "12"
    ]
    year_month = [
        (y, m)
        for y in YEARS
        for m in MONTHS
        if f"{y}_{m}.pdf" in os.listdir(
            DATA_PATH / "raw" / y
        )
    ]
    for year, month in year_month:
        table_extractor = ExtractTables(year=year, month=month)
        table_extractor.run()
