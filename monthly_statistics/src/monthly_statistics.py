from pathlib import Path
from typing import List, Tuple, Dict

import pdfplumber
import pandas as pd
import numpy as np

SECTORS = [
    'Agroalimentaire et Production', 'Assurances', 'Banques', 'Bâtiment et Matériaux de Construction',
    'Boissons', 'Chimie', 'Distributeurs', 'Electricité', 'Industrie Agricole', 'Industrie Pharmaceutique',
    "Ingénieries et Biens d'Equipement Industriels", 'Loisirs et Hôtels', 'Matériels, Logiciels et Services Informatiques',
    'Mines', 'Participation et promotion immobilières', 'Pétrole et Gaz', 'Santé', 'Services de transport',
    'Sociétés de financement et Autres Activités Financières', 'Sociétés de placement immobilier',
    'Sociétés de Portefeuilles / Holdings', 'Sylviculture et Papier', 'Télécommunications', 'Transport'
]
ASSETS = [
    'CARTIER SAADA', 'COSUMAR', 'DARI COUSPATE', 'LESIEUR CRISTAL', 'MUTANDIS SCA', 'UNIMER', 'AFMA',
    'AGMA', 'ATLANTASANAD', 'SANLAM MAROC', 'WAFA ASSURANCE', 'ATTIJARIWAFA BANK', 'BANK OF AFRICA',
    'BCP', 'BMCI', 'CDM', 'CFG BANK', 'CIH', 'AFRIC INDUSTRIES SA', 'ALUMINIUM DU MAROC',
    'CIMENTS DU MAROC', 'COLORADO', 'JET CONTRACTORS', 'LafargeHolcim Maroc', 'SGTM S.A',
    'SONASID', 'TGCC S.A', 'OULMES', 'SOCIETE DES BOISSONS DU MAROC', 'MAGHREB OXYGENE',
    'SNEP', 'AUTO HALL', 'AUTO NEJMA', 'ENNAKL', 'FENIE BROSSETTE', 'LABEL VIE', 'REALISATIONS MECANIQUES',
    'STOKVIS NORD AFRIQUE', 'TAQA MOROCCO', 'CMGP GROUP', 'PROMOPHARM S.A.', 'SOTHEMA',
    'STROC INDUSTRIE', 'RISMA', 'DISTY TECHNOLOGIES', 'DISWAY', 'HPS', 'IB MAROC.COM',
    'INVOLYS', 'M2M Group', 'MICRODATA', 'S.M MONETIQUE', 'MANAGEM', 'MINIERE TOUISSIT',
    'REBAB COMPANY', 'SMI', 'ALLIANCES', 'DOUJA PROM ADDOHA', 'RESIDENCES DAR SAADA',
    'AFRIQUIA GAZ', 'TOTALENERGIES MARKETING MAROC', 'AKDITAL', 'VICENNE', 'SODEP-Marsa Maroc',
    'CASH PLUS S.A', 'EQDOM', 'MAGHREBAIL', 'MAROC LEASING', 'SALAFIN', 'ARADEI CAPITAL', 'BALIMA',
    'IMMORENTE INVEST', 'DELTA HOLDING', 'ZELLIDJA S.A', 'MED PAPER', 'ITISSALAT AL-MAGHRIB', 'CTM'
]
DATA_PATH = Path(__file__).resolve().parents[1] / "data"

class ExtractTables:

    def __init__(self, year: str, month: str) -> None:
        self.year = year
        self.month = month
        self.pdf_path = DATA_PATH / 'raw' / year / f'{year}_{month}.pdf'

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
                            df = df.dropna(axis=1, how='all')
                            dfs.append(df)
                    tables[i] = dfs
        return tables, n_pages

    def check_columns(self, df: pd.DataFrame, column_name: str) -> pd.DataFrame:
        if df.columns[0] != column_name:
            df.columns = df[df.iloc[:,0] == column_name].values[0]
            df = df.iloc[df[df[column_name] == column_name].index[0]+1:]
            df = df.reset_index(drop=True)
        return df
    
    def process_masi_prices(self, table: pd.DataFrame) -> pd.DataFrame:
        df = table.copy()
        df = self.check_columns(df, 'Date')
        df = df.loc[:, ['Date', 'Valeur']]
        df['Date'] = pd.to_datetime(df['Date'], dayfirst=True)
        df['Valeur'] = df['Valeur'].str.replace(' ', '').str.replace(',', '.').astype(float)
        df = df.rename(columns={'Valeur': 'Price_Close'})
        return df
    
    def process_masi20_prices(self, table: pd.DataFrame) -> pd.DataFrame:
        df = table.copy()
        df = self.check_columns(df, 'Date')
        df = df.loc[:, ['Date', 'Valeur']]
        df['Date'] = pd.to_datetime(df['Date'], dayfirst=True)
        df['Valeur'] = df['Valeur'].str.replace(' ', '').str.replace(',', '.').astype(float)
        df = df.rename(columns={'Valeur': 'Price_Close'})
        return df
    
    def process_index_prices(self, table: pd.DataFrame) -> pd.DataFrame:
        df = table.copy()
        df = self.check_columns(df, 'Année')
        months_mapping = {
            'janvier': '01', 'février': '02', 'mars': '03',
            'avril': '04', 'mai': '05', 'juin': '06',
            'juillet': '07', 'août': '08', 'septembre': '09',
            'octobre': '10', 'novembre': '11', 'décembre': '12'
        }
        timestamps = [
            pd.to_datetime(f"{year}-{months_mapping[month]}")
            for year, month in zip(
                df.columns[1:].to_list(),
                df.iloc[0, 1:].to_list()
            )
        ]

        df = df.T.reset_index(drop=True).drop(columns=0)
        df.columns = df.iloc[0].to_list()
        df = df.drop(0)
        df = df.apply(lambda x: x.str.replace(' ', '').str.replace(',', '.').replace('', np.nan).astype(float))
        df.columns = [col.upper() for col in df.columns]
        df['Date'] = timestamps
        df = df.melt(id_vars=['Date'], var_name='Index_Name', value_name='Price_Close')
        return df
    
    def process_index_hlc(self, table: pd.DataFrame) -> pd.DataFrame:
        df = table.copy()
        df = self.check_columns(df, 'Indice')
        df = df.drop(columns=['Performanc\ne annuelle'])
        df.columns = [
            'Index_Name',
            'Last_Month_Close',
            'Current_Month_Close',
            'Current_Month_Low',
            'Current_Month_High',
            'Current_Year_Low',
            'Current_Year_High'
        ]

        for col in df.columns:
            if col != 'Index_Name':
                df[col] = (
                    df[col]
                    .str.replace(' ', '')
                    .str.replace(',', '.')
                    .replace('', np.nan)
                    .astype(float)
                )
        df['Index_Name'] = df['Index_Name'].str.upper()
        return df
        
    def process_sector_volume(self, table: pd.DataFrame) -> pd.DataFrame:
        df = table.copy()
        df = self.check_columns(df, 'Secteur')
        df.columns = [
            f"{str(col).strip()} {str(ext).strip()}".strip()
            for col, ext in zip(df.columns.to_series().ffill(), df.iloc[0])
        ]
        df = df.drop([0, len(df)-1])
        for col in df.columns:
            if "Secteur" not in col:
                df[col] = df[col].replace('-', '0')
                df[col] = df[col].str.replace(' ', '').str.replace(',', '.')
                df[col] = df[col].astype(float)
        df.columns = [
            'Sector',
            'Number_of_Assets',
            'Central_Market_MAD',
            'Central_Market_Shares',
            'Institutional_Market_MAD',
            'Institutional_Market_Shares',
            'Market_Capitalization'
        ]
        return df

    def process_assets_volume(self, tables: List[pd.DataFrame]) -> pd.DataFrame:
        dfs = [
            self.check_columns(
                table, 'Secteur / Instrument'
            ).dropna(subset=['Secteur / Instrument']).dropna(axis=1, how='all')
            for table in tables
        ]
        df = pd.concat(dfs).drop_duplicates(ignore_index=True)

        sector_col = []
        instrument_col = []

        current_sector = None
        for val in df['Secteur / Instrument']:
            if val in SECTORS:
                current_sector = val
                sector_col.append(val)
                instrument_col.append(None)
            else:
                sector_col.append(current_sector)
                instrument_col.append(val)

        df.insert(0, 'Sector', sector_col)
        df.insert(1, 'Instrument', instrument_col)
        df = df.drop(columns=['Secteur / Instrument'])
        df = df.dropna(subset=['Instrument'])
        df = df[df['Instrument'].isin(ASSETS)]
        df = df.reset_index(drop=True)

        cols_to_convert = [col for col in df.columns if col not in ['Sector', 'Instrument']]
        for col in cols_to_convert:
            df[col] = df[col].replace('-', '0')
            df[col] = df[col].str.replace(' ', '').str.replace(',', '.').astype(float)

        df.columns = [
            'Sector',
            'Asset',
            'Number_of_Shares',
            'Current_Month_Close',
            'Market_Capitalization'
        ]
        return df

    def process_assets_hlc(self, tables: List[pd.DataFrame]) -> pd.DataFrame:
        dfs = []
        for t in tables:
            table = t.copy()
            table = self.check_columns(table, 'Classe / Instrument')
            
            sector_col = []
            instrument_col = []

            current_sector = None
            for val in table['Classe / Instrument']:
                if val in SECTORS:
                    current_sector = val
                    sector_col.append(val)
                    instrument_col.append(None)
                else:
                    sector_col.append(current_sector)
                    instrument_col.append(val)

            table.insert(0, 'Sector', sector_col)
            table.insert(1, 'Instrument', instrument_col)
            table = table.drop(columns=['Classe / Instrument'])
            table = table.dropna(subset=['Instrument'])

            table.columns = [
                f"{str(col).strip()} {str(ext).strip()}".strip()
                for col, ext in zip(table.columns.to_series().ffill(), table.iloc[0].fillna(''))
            ]
            table = table.drop(0).dropna(axis=1, how='all')

            dfs.append(table)

        df = pd.concat(dfs).drop_duplicates(ignore_index=True)
        df = df.drop(columns=['Variatio\nn\nmensuel\nle (3)', 'Variatio\nn\nannuelle\n(3)'])
        df = df[df['Instrument'].isin(ASSETS)]
        df = df.reset_index(drop=True)

        cols_to_convert = [col for col in df.columns if col not in ['Sector', 'Instrument']]
        for col in cols_to_convert:
            df[col] = df[col].str.replace(' ', '').str.replace(',', '.').replace('-', np.nan).astype(float)

        df.columns = [
            'Sector',
            'Asset',
            'Current_Month_High',
            'Current_Month_Low',
            'Current_Year_High',
            'Current_Year_Low',
            'Last_Year_Close',
            'Last_Month_Close',
        ]
        for col in ['Current_Month_High', 'Current_Month_Low', 'Current_Year_High', 'Current_Year_Low']:
            df[col] = df[col].fillna(df['Last_Year_Close'])
        return df
        
    def process_assets_central_mkt(self, tables: List[pd.DataFrame]) -> pd.DataFrame:
        dfs = []
        for t in tables:
            table = t.copy()
            table = self.check_columns(table, 'Classe / Instrument')
            table.columns = [
                f"{str(col).strip()} {str(ext).strip()}".strip()
                for col, ext in zip(table.columns.to_series().ffill(), table.iloc[0].fillna(''))
            ]
            table = table.drop(0).dropna(axis=1, how='all')
            dfs.append(table)
        df = pd.concat(dfs).drop_duplicates(ignore_index=True)
        df = df[df['Classe / Instrument'].isin(ASSETS)]

        cols_drop = ['Moyenne Quotidienne Nb titres', 'Moyenne Quotidienne']
        cols_drop.append('Nb\nséan\nces' if 'Nb\nséan\nces' in df.columns else 'Fréq.v\nal')
        df = df.drop(columns=cols_drop)

        cols_to_convert = [col for col in df.columns if col not in ['Classe / Instrument']]
        for col in cols_to_convert:
            df[col] = df[col].str.replace(' ', '').str.replace(',', '.').astype(float)

        df.columns = [
            'Asset',
            'Transactions_Shares',
            'Transactions_MAD',
            'Transactions_Count'
        ]
        return df
    
    def process_assets_institutional_mkt(self, table: pd.DataFrame) -> pd.DataFrame:
        df = table.copy()
        df = self.check_columns(df, 'Classe / Instrument').dropna(axis=1, how='all')
        df = df[df['Classe / Instrument'].isin(ASSETS)]

        cols_to_convert = [col for col in df.columns if col not in ['Classe / Instrument']]
        for col in cols_to_convert:
            df[col] = df[col].str.replace(' ', '').str.replace(',', '.').astype(float)
        
        df.columns = [
            'Asset',
            'Transactions_Shares',
            'Transactions_Count',
            'Transactions_MAD'
        ]
        return df
    
    def run(self) -> None:
        tables, n_pages = self.get_tables()

        table_masi = tables[8][0]
        table_masi20 = tables[8][1]
        table_index_prices = tables[9][0]
        table_index_hlc = tables[10][0]
        table_sector_volume = tables[11][0]
        tables_assets_volume = [tables[13][0], tables[14][0], tables[15][0]]
        tables_assets_hlc = [tables[16][0], tables[17][0], tables[18][0]]
        tables_assets_central_mkt_mtd = [tables[20][0], tables[21][0], tables[22][0]]
        tables_assets_central_mkt_ytd = [tables[23][0], tables[24][0]]
        table_assets_institutional_mkt_mtd = tables[26][0].copy() if n_pages == 31 else tables[25][0].copy()
        table_assets_institutional_mkt_ytd = tables[27][0].copy() if n_pages == 31 else tables[26][0].copy()

        df_masi = self.process_masi_prices(table_masi)
        df_masi20 = self.process_masi20_prices(table_masi20)
        df_index_prices = self.process_index_prices(table_index_prices)
        df_index_hlc = self.process_index_hlc(table_index_hlc)
        df_sector_volume = self.process_sector_volume(table_sector_volume)
        df_assets_volume = self.process_assets_volume(tables_assets_volume)
        df_assets_hlc = self.process_assets_hlc(tables_assets_hlc)
        df_assets_central_mkt_mtd = self.process_assets_central_mkt(tables_assets_central_mkt_mtd)
        df_assets_central_mkt_ytd = self.process_assets_central_mkt(tables_assets_central_mkt_ytd)
        df_assets_institutional_mkt_mtd = self.process_assets_institutional_mkt(table_assets_institutional_mkt_mtd)
        df_assets_institutional_mkt_ytd = self.process_assets_institutional_mkt(table_assets_institutional_mkt_ytd)

        output_dir = DATA_PATH / 'processed' / self.year / self.month
        output_dir.mkdir(parents=True, exist_ok=True)
        save_map = {
            'masi.csv': df_masi,
            'masi20.csv': df_masi20,
            'index_prices.csv': df_index_prices,
            'index_hlc.csv': df_index_hlc,
            'sector_volume.csv': df_sector_volume,
            'assets_volume.csv': df_assets_volume,
            'assets_hlc.csv': df_assets_hlc,
            'assets_central_market_mtd.csv': df_assets_central_mkt_mtd,
            'assets_central_market_ytd.csv': df_assets_central_mkt_ytd,
            'assets_institutional_market_mtd.csv': df_assets_institutional_mkt_mtd,
            'assets_institutional_market_ytd.csv': df_assets_institutional_mkt_ytd,
        }
        for filename, df in save_map.items():
            df.to_csv(output_dir / filename, index=False)

if __name__ == '__main__':
    years = ['2023', '2024', '2025']
    months = [
        '01', '02', '03', '04', '05', '06',
        '07', '08', '09', '10', '11', '12'
    ]
    year_month = [(y, m) for y in years for m in months]
    year_month = year_month + [('2026', '01'), ('2026', '02'),]
    for year, month in year_month:
        table_extractor = ExtractTables(year=year, month=month)
        table_extractor.run()
