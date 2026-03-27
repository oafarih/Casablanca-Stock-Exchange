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
DATA_PATH = Path(__file__).resolve().parent / "data"

def get_text(pdf_path: Path) -> str:
    content: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text() or ""
            content.append(page_text)
    return "".join(content)

def format_numbers(tokens: list) -> list:
    merged = []
    i = 0
    while i < len(tokens):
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

def process_assets_ohlc(text: str) -> pd.DataFrame:
    rows = []
    for line in text.split('\n'):
        isin_match = re.search(r'MA000001\d{4}', line)
        if not isin_match:
            continue

        isin = isin_match.group()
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
        row = [isin, designation] + price_tokens
        rows.append(row)

    max_len = max(len(r) for r in rows)
    rows = [r + [None] * (max_len - len(r)) for r in rows]

    col_names = [
        "ISIN",
        "Asset",
        "Open",
        "Close",
        "High",
        "Low"
    ]
    df = pd.DataFrame(rows, columns=col_names)
    df = df.loc[df["Asset"].isin(ASSETS)]
    for col in col_names:
        if col not in ["ISIN", "Asset"]:
            df[col] = df[col].str.replace(",", ".", regex=False).replace("-", np.nan).astype(float)
    cols_to_fill = ["Open", "High", "Low"]
    for col in cols_to_fill:
        df[col] = df[col].fillna(df["Close"])

    return df

def process_indexes_close(text: str) -> pd.DataFrame:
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
            value_str = line[len('MASI 20'):].strip()
        else:
            value_match = re.search(r'(\d[\d\s]*(?:,\d+)?)$', line)
            if not value_match:
                continue
            name = line[:value_match.start()].strip()
            value_str = value_match.group(1).strip()

        value = value_str.replace(' ', '').replace(',', '.')
        rows.append([name, value])

    df = pd.DataFrame(rows, columns=["Index", "Close"])
    df["Index"] = df["Index"].apply(lambda x: x.upper())
    df = df.loc[df["Index"].isin(INDEXES)]
    df["Close"] = df["Close"].astype(float)
    return df

def extract_one_pdf(pdf_path: Path) -> None:
    text = get_text(pdf_path)
    df_asset_ohlc = process_assets_ohlc(text)
    df_index_close = process_indexes_close(text)

    date = pd.to_datetime(pdf_path.stem.split("_")[0])
    df_asset_ohlc["Date"] = date
    df_index_close["Date"] = date

    out_dir = DATA_PATH / "processed" / pdf_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    df_asset_ohlc.to_csv(out_dir / "asset_ohlc.csv", index=False)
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
