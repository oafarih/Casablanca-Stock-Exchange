import re
from pathlib import Path

import pandas as pd
import numpy as np
import pdfplumber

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
INDEXES = [
    'MASI', 'MASI RENTABILITE BRUT', 'MASI RENTABILITE NET', 'MASI (USD)', 'MASI (EUR)',
    'MASI 20', 'MASI MID AND SMALL CAP', 'MASI ESG', 'MASI AGROALIMENTAIRE / PRODUCTION', 'MASI ASSURANCES',
    'MASI BATIMENT ET MATERIAUX DE CONSTRUCTION', 'MASI BANQUES', 'MASI BOISSONS', 'MASI CHIMIE',
    'MASI DISTRIBUTEURS', 'MASI ELECTRICITE', 'MASI INDUSTRIE AGRICOLE', 'MASI INDUSTRIE PHARMACEUTIQUE',
    'MASI INGENIERIES ET BIENS D’EQUIPEMENT INDUSTRIELS', 'MASI PARTICIPATION ET PROMOTION IMMOBILIERES',
    'MASI LOISIRS ET HOTELS', 'MASI MATERIELS,LOGICIELS ET SERVICES INFORMATIQUES', 'MASI MINES',
    'MASI PETROLE ET GAZ', 'MASI SYLVICULTURE ET PAPIER', 'MASI SANTE', 'MASI SERVICES DE TRANSPORT',
    'MASI SOCIETE DE FINANCEMENT ET AUTRES ACTIVITES FINA', 'MASI SOCIETES DE PORTEFEUILLES - HOLDINGS',
    'MASI SOCIETES DE PLACEMENT IMMOBILIER', 'MASI TELECOMMUNICATIONS', 'MASI TRANSPORT'
]
SECTORS_ABREVIATION = [
    'AGR', 'ASS', 'BAN', 'BMC', 'BOI', 'CHI',
    'DIS', 'ELC', 'IAG', 'IBE', 'IMM', 'LH',
    'LSI', 'MIN', 'PEG', 'PHA', 'SAN', 'SDT',
    'SFA', 'SP', 'SPH', 'SPI', 'TCO', 'TRP'
]
TABLE_TITLES = {
    "ASSET_OHLC": [
        "marche principal - actions\n",
        "mmaarrcchhee pprriinncciippaall -- aaccttiioonnss\n"
    ],
    "ASSET_TRANSACTIONS": [
        "physionomie des transactions\n",
        "pphhyyssiioonnoommiiee ddeess ttrraannssaaccttiioonnss\n"
    ],
    "INDEX_PRICE": [
        "indices",
        "iinnddiicceess"
    ]
}
DATA_PATH = Path(__file__).resolve().parent / "data"

def get_text(pdf_path: Path) -> dict[int, str]:
    text: dict[int, str] = {}
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text[i] = page.extract_text() or ""
    return text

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

def format_numbers(tokens: list, is_transaction: bool = False) -> list:
    merged = []
    i = 0
    while i < len(tokens):        
        if is_transaction:
            if (i + 1 < len(tokens) and
                re.match(r'^\d+$', tokens[i]) and
                re.match(r'^\d+,\d+$', tokens[i + 1])):
                prev_is_number = i > 0 and re.match(r'^\d+,\d+$', merged[-1]) if merged else False
                if not prev_is_number:
                    merged.append(tokens[i] + tokens[i + 1])
                    i += 2
                    continue
            merged.append(tokens[i])
            i += 1
        else:
            if (i + 1 < len(tokens) and
                re.match(r'^\d+$', tokens[i]) and
                re.match(r'^\d+,\d+$', tokens[i + 1])):
                merged.append(tokens[i] + tokens[i + 1])
                i += 2
            else:
                merged.append(tokens[i])
                i += 1
    return merged

def check_numeric_or_status(tok: str) -> bool:
    if tok in ('-', 'T', 'NT', 'S'):
        return True
    if re.match(r'^\d+,\d+$', tok):
        return True
    return False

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

def extract_capital_sector_par(line: str) -> tuple[str | None, str | None, str | None]:
    tokens = line.split()
    for i, tok in enumerate(tokens):
        if tok in SECTORS_ABREVIATION and i > 0:
            sector = tok
            par_value = tokens[i - 1]
            capital = ''.join(tokens[:i - 1])
            return capital, sector, par_value
    return None, None, None

def process_asset_ohlc(text: str) -> pd.DataFrame:
    rows = []
    for line in text.split('\n'):
        isin_match = re.search(r'MA000001\d{4}', line)
        if not isin_match:
            continue

        isin = isin_match.group()
        capital, sector, par_value = extract_capital_sector_par(line)

        tokens = format_numbers(line[isin_match.end():].strip().split())

        desig_tokens = []
        rest_tokens = []
        passed = False
        for tok in tokens:
            if not passed and not check_numeric_or_status(tok):
                desig_tokens.append(tok)
            else:
                passed = True
                rest_tokens.append(tok)

        price_tokens = []
        for tok in rest_tokens:
            if tok in ('T', 'NT', 'S'):
                break
            price_tokens.append(tok)

        designation = ' '.join(desig_tokens)
        row = [isin, designation, capital, sector, par_value] + price_tokens
        rows.append(row)

    if not rows:
        return pd.DataFrame(columns=["ISIN", "Asset", "Number_of_Shares", "Sector_Abreviation", "Par_Value", "Open", "Close", "High", "Low"])

    max_len = max(len(r) for r in rows)
    rows = [r + [None] * (max_len - len(r)) for r in rows]

    col_names = ["ISIN", "Asset", "Number_of_Shares", "Sector_Abreviation", "Par_Value", "Open", "Close", "High", "Low"]
    df = pd.DataFrame(rows, columns=col_names)
    df = df.loc[df["Asset"].isin(ASSETS)]

    for col in col_names:
        if col not in ["ISIN", "Asset", "Sector_Abreviation"]:
            df[col] = clean_numeric_series(df[col], dash_replacement=np.nan)

    cols_to_fill = ["Open", "High", "Low"]
    for col in cols_to_fill:
        df[col] = df[col].fillna(df["Close"])

    df["Number_of_Shares"] = df["Number_of_Shares"].astype(int)
    df["Par_Value"] = df["Par_Value"].astype(int)

    return df

def process_asset_transactions(text: str) -> pd.DataFrame:
    rows = []
    for line in text.split('\n'):
        line = line.strip()
        if not line:
            continue
        if 'DROITS' in line or 'TRANSFERTS' in line:
            break
        tokens = format_numbers(line.split(), is_transaction=True)
        split_idx = None
        for i, tok in enumerate(tokens):
            if re.match(r'^\d+,\d+$', tok):
                split_idx = i
                break
        if split_idx is None or split_idx == 0:
            continue
        instrument = ' '.join(tokens[:split_idx])
        if instrument not in ASSETS:
            continue
        numeric = tokens[split_idx:]
        if len(numeric) < 4:
            continue
        rows.append([instrument] + numeric[:4])

    df = pd.DataFrame(rows)
    df.columns = [
        "Asset",
        "Price",
        "Quantity",
        "Quantity_MAD",
        "Number_of_Contracts"
    ]
    for col in df.columns:
        if col != "Asset":
            df[col] = clean_numeric_series(df[col])
    return df

def process_index_close(text: str) -> pd.DataFrame:
    rows = []
    for line in text.split('\n'):
        if not line.strip().startswith('MASI'):
            continue

        pct_match = re.search(r'-?\d+[,\.]\d+\s*%', line)
        if not pct_match:
            continue
        line = line[:pct_match.start()].strip()

        # Edge case: MASI 20
        if re.match(r'^MASI 20\b', line):
            name = 'MASI 20'
            value = line[len('MASI 20'):].strip()
        else:
            value_match = re.search(r'(\d[\d\s]*(?:,\d+)?)$', line)
            if not value_match:
                continue
            name = line[:value_match.start()].strip()
            value = value_match.group(1).strip()

        rows.append([name, value])

    df = pd.DataFrame(rows, columns=["Index", "Close"])
    df["Index"] = df["Index"].apply(lambda x: x.upper())
    df = df.loc[df["Index"].isin(INDEXES)]
    df["Close"] = clean_numeric_series(df["Close"])
    return df

def extract_one_pdf(pdf_path: Path) -> None:
    text = get_text(pdf_path)
    tables_page = get_table_pages(text, TABLE_TITLES)

    text_asset_ohlc = "".join([text[p] for p in tables_page["ASSET_OHLC"]])
    text_asset_transactions = "".join([text[p] for p in tables_page["ASSET_TRANSACTIONS"]])
    text_index_close = "".join([text[p] for p in tables_page["INDEX_PRICE"]])

    df_asset_ohlc = process_asset_ohlc(text_asset_ohlc)
    df_asset_transactions = process_asset_transactions(text_asset_transactions)
    df_index_close = process_index_close(text_index_close)

    date = pd.to_datetime(pdf_path.stem.split("_")[0])
    df_asset_ohlc["Date"] = date
    df_asset_transactions["Date"] = date
    df_index_close["Date"] = date

    out_dir = DATA_PATH / "processed" / pdf_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    df_asset_ohlc.to_csv(out_dir / "asset_ohlc.csv", index=False)
    df_asset_transactions.to_csv(out_dir / "asset_transactions.csv", index=False)
    df_index_close.to_csv(out_dir / "index_close.csv", index=False)

def main() -> None:
    raw_dir = DATA_PATH / "raw"

    if not raw_dir.is_dir():
        return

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
