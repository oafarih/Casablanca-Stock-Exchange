from pathlib import Path

import pdfplumber
import pandas as pd
import numpy as np

SECTORS = [
    "Agroalimentaire et Production", "Assurances", "Banques", "Bâtiment et Matériaux de Construction",
    "Boissons", "Chimie", "Distributeurs", "Electricité", "Industrie Agricole", "Industrie Pharmaceutique",
    "Ingénieries et Biens d'Equipement Industriels", "Loisirs et Hôtels", "Matériels, Logiciels et Services Informatiques",
    "Mines", "Participation et promotion immobilières", "Pétrole et Gaz", "Santé", "Services de transport",
    "Sociétés de financement et Autres Activités Financières", "Sociétés de placement immobilier",
    "Sociétés de Portefeuilles / Holdings", "Sylviculture et Papier", "Télécommunications", "Transport"
]
INDEXES = [
    'MASI', 'MASI (EUR)', 'MASI (USD)', 'MASI RENTABILITE BRUT', 'MASI RENTABILITE NET', 'MASI 20',
    'MASI ESG', 'MASI MID AND SMALL CAP', 'MASI AGROALIMENTAIRE / PRODUCTION', 'MASI ASSURANCES',
    'MASI BATIMENT ET MATERIAUX DE CONSTRUCTION', 'MASI BANQUES', 'MASI BOISSONS', 'MASI CHIMIE',
    'MASI DISTRIBUTEURS', 'MASI ELECTRICITE', 'MASI INGENIERIES ET BIENS D’EQUIPEMENT INDUSTRIELS',
    'MASI PARTICIPATION ET PROMOTION IMMOBILIERES', 'MASI LOISIRS ET HOTELS',
    'MASI MATERIELS,LOGICIELS ET SERVICES INFORMATIQUES', 'MASI MINES', 'MASI PETROLE ET GAZ',
    'MASI INDUSTRIE PHARMACEUTIQUE', 'MASI SANTE', 'MASI SERVICES DE TRANSPORT',
    'MASI SOCIETE DE FINANCEMENT ET AUTRES ACTIVITES FINANCIE', 'MASI SOCIETES DE PORTEFEUILLES - HOLDINGS',
    'MASI SOCIETES DE PLACEMENT IMMOBILIER', 'MASI SYLVICULTURE ET PAPIER',
    'MASI TELECOMMUNICATIONS', 'MASI TRANSPORT', 'MASI INDUSTRIE AGRICOLE'
]
SEGMENTS = [
    "Principal A", "Principal B", "Principal F", "Alternatif A"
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
TABLE_TITLES = {
    "MASI_PRICE": [
        "evolution journaliere des indices masi et masi 20\n",
        "eevvoolluuttiioonn jjoouurrnnaalliieerree ddeess iinnddiicceess mmaassii eett mmaassii 2200\n"
    ],
    "INDEX_OHLC": [
        "evolution mensuelle des indices\n",
        "eevvoolluuttiioonn mmeennssuueellllee ddeess iinnddiicceess\n"
    ],
    "SECTOR_VOLUME": [
        "statistiques parsecteur\n",
        "ssttaattiissttiiqquueess ppaarr sseecctteeuurr\n"
    ],
    "SEGMENT_VOLUME": [
        "statistiques par compartiment\n",
        "ssttaattiissttiiqquueess ppaarr ccoommppaarrttiimmeenntt\n"
    ],
    "ASSET_CAPITALIZATION": [
        "capitalisation boursiere\n",
        "ccaappiittaalliissaattiioonn bboouurrssiieerree\n"
    ],
    "ASSET_CENTRAL_MKT_VOLUME": [
        "statistiques par instrument\ncumul mois - marche central\n",
        "ssttaattiissttiiqquueess ppaarr iinnssttrruummeenntt\nccuummuull mmooiiss -- mmaarrcchhee cceennttrraall\n"
    ],
    "ASSET_BLOCK_MKT_VOLUME": [
        "statistiques par instrument -marche de blocs-mensuel\n",
        "ssttaattiissttiiqquueess ppaarr iinnssttrruummeenntt --mmaarrcchhee ddee bbllooccss--mmeennssuueell\n"
    ]
}
FR_MONTHS_MAP = {
    "janvier": "01", "février": "02", "mars": "03",
    "avril": "04", "mai": "05", "juin": "06",
    "juillet": "07", "août": "08", "septembre": "09",
    "octobre": "10", "novembre": "11", "décembre": "12"
}
DATA_PATH = Path(__file__).resolve().parent / "data"

def get_text(pdf_path: Path) -> dict[int, str]:
    content: dict[int, str] = {}
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            page_text = page.extract_text() or ""
            content[i] = page_text
    return content

def get_table_pages(pdf_path: Path, titles: dict[str, list[str]]) -> dict[str, list[int]]:
    content = get_text(pdf_path)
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
                    table_pages[table_name].append(page_num+1)
    return table_pages

def get_tables(pdf_path: Path) -> dict[int, list[pd.DataFrame]]:
    tables: dict[int, list[pd.DataFrame]] = {}
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            page_tables = page.extract_tables()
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
    return tables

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
    return cleaned.astype(float)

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
        "Blockt_MAD",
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

def process_assets_capitalization(tables: list[pd.DataFrame]) -> pd.DataFrame:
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
        df.loc[df["Instrument"].isin(ASSETS)]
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

def process_assets_central_mkt(tables: list[pd.DataFrame]) -> pd.DataFrame:
    dfs = []
    for t in tables:
        table = t.copy()
        table = check_columns(table, "Classe / Instrument")
        table = table.iloc[1:].dropna(axis=1, how="all")
        dfs.append(table)

    df = pd.concat(dfs).drop_duplicates(ignore_index=True)
    df = df[df["Classe / Instrument"].isin(ASSETS)]
    df = df.iloc[:, :-3]
    df.columns = ["Asset", "Transactions_Shares", "Transactions_MAD", "Transactions_Count"]
    for col in df.columns:
        if col != "Asset":
            df[col] = clean_numeric_series(df[col])
    return df

def process_assets_block_mkt(table: pd.DataFrame) -> pd.DataFrame:
    df = table.copy()
    df = check_columns(df, "Classe / Instrument").dropna(axis=1, how="all")
    df = df[df["Classe / Instrument"].isin(ASSETS)]
    df.columns = ["Asset", "Transactions_Shares", "Transactions_Count", "Transactions_MAD"]
    for col in df.columns:
        if col != "Asset":
            df[col] = clean_numeric_series(df[col])
    return df

def extract_one_pdf(pdf_path: Path) -> None:
    tables = get_tables(pdf_path)
    tables_page = get_table_pages(pdf_path, TABLE_TITLES)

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
        "assets_capitalization": process_assets_capitalization(tables_assets_volume),
        "assets_central_volume": process_assets_central_mkt(tables_assets_central_mkt_mtd),
        "assets_block_volume": process_assets_block_mkt(table_assets_block_mkt_mtd),
    }

    out_dir = DATA_PATH / "processed" / pdf_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    for filename, df in data.items():
        df.to_csv(out_dir / f"{filename}.csv", index=False)

def main() -> None:
    raw_dir = DATA_PATH / "raw"
    processed_dir = DATA_PATH / "processed"

    if not raw_dir.is_dir():
        return

    processed_dir.mkdir(parents=True, exist_ok=True)
    for pdf_path in sorted(raw_dir.glob("*.pdf")):
        out_dir = processed_dir / pdf_path.stem
        if out_dir.exists():
            continue
        extract_one_pdf(pdf_path)

if __name__ == "__main__":
    main()
