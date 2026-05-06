import re

import pandas as pd
import numpy as np
import pdfplumber

from src.constants import Path, DATA_PATH, ASSETS, INDEXES, SECTORS_ABBREVIATION, TABLE_TITLES_DAILY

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

def format_numbers(line: str) -> list:
    tokens = line.split()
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

def format_transactions_numbers(line: str):
    _decimal = re.compile(r'^\d+,\d+$')
    _integer = re.compile(r'^\d+$')
    def _fr_float(tokens: list[str]) -> float:
        return float(''.join(tokens).replace(',', '.'))
    def _fr_int(tokens: list[str]) -> int:
        return int(''.join(tokens))

    def _find_best_split(
            middle: list[str],
            decimal_tok: str,
            price: float,
            contracts: int,
        ) -> tuple[int, float] | None:
        candidates = []
    
        for k in range(1, len(middle) + 1):
            try:
                qty = _fr_int(middle[:k])
                qty_mad = _fr_float(middle[k:] + [decimal_tok])
            except ValueError:
                continue
    
            if qty <= 0 or qty_mad <= 0:
                continue
    
            direct = abs(price * qty - qty_mad) / qty_mad < 0.015
            ratio = qty_mad / price
            ratio_clean = abs(ratio - round(ratio)) / max(ratio, 1) < 0.01
            lot_clean = contracts > 0 and qty % contracts == 0
    
            candidates.append({
                "k": k, "qty": qty, "qty_mad": qty_mad,
                "direct": direct,
                "ratio_clean": ratio_clean,
                "lot_clean": lot_clean,
            })
    
        if not candidates:
            return None
    
        # Level 1: exactly one direct invariant match
        direct_hits = [c for c in candidates if c["direct"]]
        if len(direct_hits) == 1:
            c = direct_hits[0]
            return c["qty"], c["qty_mad"]
    
        # Level 2+3: score by (ratio_clean AND lot_clean, ratio_clean, lot_clean, k)
        scored = sorted(
            candidates,
            key=lambda c: (
                -(c["ratio_clean"] and c["lot_clean"]),
                -c["ratio_clean"],
                -c["lot_clean"],
                c["k"],
            ),
        )
        best = scored[0]
        return best["qty"], best["qty_mad"]

    tokens = line.split()
    if not tokens:
        return None
 
    # locate the two decimal tokens
    dec_positions = [i for i, t in enumerate(tokens) if _decimal.match(t)]
    if len(dec_positions) < 2:
        return None # not a 5-column transaction line
 
    D1, D2 = dec_positions[0], dec_positions[1]
 
    # D2 must be the second-to-last token (last is contracts)
    if D2 != len(tokens) - 2:
        return None
 
    if not _integer.match(tokens[-1]):
        return None
    contracts = int(tokens[-1])
 
    # price: integer tokens immediately before D1, then D1
    j = D1 - 1
    while j >= 0 and _integer.match(tokens[j]):
        j -= 1
    price_tokens = tokens[j + 1 : D1 + 1]
    price = _fr_float(price_tokens)
 
    asset = ' '.join(tokens[:j + 1])
 
    # middle span between D1 and D2
    middle = tokens[D1 + 1 : D2]
 
    result = _find_best_split(middle, tokens[D2], price, contracts)
 
    if result is None:
        return {
            "_parse_warning": "no valid split found",
            "Asset": asset,
            "Price": price,
            "Quantity": None,
            "Quantity_MAD": None,
            "Number_of_Contracts": contracts,
        }
 
    qty, qty_mad = result
    return {
        "Asset": asset,
        "Price": price,
        "Quantity": qty,
        "Quantity_MAD": qty_mad,
        "Number_of_Contracts": contracts,
    }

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
        if tok in SECTORS_ABBREVIATION and i > 0:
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

        tokens = format_numbers(line[isin_match.end():].strip())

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
        return pd.DataFrame(columns=["ISIN", "Asset", "Number_of_Shares", "Sector_Abbreviation", "Par_Value", "Open", "Close", "High", "Low"])

    max_len = max(len(r) for r in rows)
    rows = [r + [None] * (max_len - len(r)) for r in rows]

    col_names = ["ISIN", "Asset", "Number_of_Shares", "Sector_Abbreviation", "Par_Value", "Open", "Close", "High", "Low"]
    df = pd.DataFrame(rows, columns=col_names)
    df = df.loc[df["Asset"].isin(ASSETS)]

    for col in col_names:
        if col not in ["ISIN", "Asset", "Sector_Abbreviation"]:
            df[col] = clean_numeric_series(df[col], dash_replacement=np.nan)

    cols_to_fill = ["Open", "High", "Low"]
    for col in cols_to_fill:
        df[col] = df[col].fillna(df["Close"])

    df["Number_of_Shares"] = df["Number_of_Shares"].astype(int)
    df["Par_Value"] = df["Par_Value"].astype(int)

    return df

def process_asset_transactions(text: str) -> pd.DataFrame:
    rows = []
    warnings = []
 
    for line in text.split('\n'):
        line = line.strip()
        if not line:
            continue
        if any(title in line for title in ["MARCHE DE BLOCS", "DROITS", "TRANSFERTS"]):
            break
 
        result = format_transactions_numbers(line)
        if result is None:
            continue
 
        warn = result.pop("_parse_warning", None)
        rows.append(result)
        if warn:
            warnings.append((result["Asset"], warn))
 
    if not rows:
        return pd.DataFrame(
            columns=["Asset", "Price", "Quantity", "Quantity_MAD", "Number_of_Contracts"]
        )
 
    df = pd.DataFrame(rows)
    df = df.loc[df["Asset"].isin(ASSETS)]
    df["Price"] = pd.to_numeric(df["Price"], errors="coerce")
    df["Quantity"] = pd.to_numeric(df["Quantity"], errors="coerce")
    df["Quantity_MAD"] = pd.to_numeric(df["Quantity_MAD"], errors="coerce")
    df["Number_of_Contracts"] = pd.to_numeric(df["Number_of_Contracts"], errors="coerce")
 
    if warnings:
        for asset, msg in warnings:
            print(f"parse_transaction: {asset}: {msg}", stacklevel=2)
 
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
    tables_page = get_table_pages(text, TABLE_TITLES_DAILY)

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

    out_dir = DATA_PATH / "extracted" / "daily" / pdf_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    df_asset_ohlc.to_csv(out_dir / "asset_ohlc.csv", index=False)
    df_asset_transactions.to_csv(out_dir / "asset_transactions.csv", index=False)
    df_index_close.to_csv(out_dir / "index_close.csv", index=False)

def main() -> None:
    raw_dir = DATA_PATH / "raw" / "daily"

    if not raw_dir.is_dir():
        return

    raw_dir = DATA_PATH / "raw" / "daily"
    extracted_dir = DATA_PATH / "extracted" / "daily"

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
