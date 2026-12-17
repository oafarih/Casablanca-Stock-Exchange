import argparse
import datetime as dt
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
import pdfplumber
from sqlalchemy import Engine, delete, select

from app.constants import (
    ASSETS,
    INDEX_NAME_CHANGE,
    INDEX_PREFIX,
    INDEXES,
    ISIN_CHANGE,
    NAME_CHANGE,
    NON_STOCK_PREFIXES,
    RAW_PATH,
    REMOVED_ASSETS,
    REPORTS_DIR,
    SECTOR_INDEXES,
    SECTORS,
    TABLE_TITLES_DAILY,
)
from app.db.models import (
    BulletinIndex,
    BulletinPrice,
    BulletinTransaction,
    IngestedReport,
)
from app.db.ops import insert_frame, mark_ingested
from app.db.session import get_engine
from app.log import logged

PDF_PATTERN = "*.pdf"
PROG = "python -m app.extract.extract_reports"
REDO_HELP = "forget the reports dated on or after YYYY-MM-DD and extract them again"
REDO_ALL_HELP = "forget every report and extract them all again"
KNOWN_ASSETS = {**REMOVED_ASSETS, **ASSETS}
KNOWN_NAMES = frozenset(KNOWN_ASSETS.values())
NAME_REPLACEMENTS = {old: new for old, (new, _) in NAME_CHANGE.items()}
ISIN_REPLACEMENTS = {old: new for old, (new, _) in ISIN_CHANGE.items()}
NUMBERED_INDEX = re.compile(r"^(MA?SI 20)\b")
AMPERSAND = "&"
AND_WORD = " ET "


def get_text(pdf_source) -> dict[int, str]:
    text: dict[int, str] = {}
    with pdfplumber.open(pdf_source) as pdf:
        for i, page in enumerate(pdf.pages):
            text[i] = page.extract_text() or ""
    return text


def get_table_pages(
        content: dict[int, str], titles: dict[str, list[str]]
    ) -> dict[str, list[int]]:
    table_pages: dict[str, list[int]] = {}
    for page_num, page_content in content.items():
        norm_content = page_content.lower().replace(" ", "").replace("-", "")
        for table_name, table_titles in titles.items():
            table_pages.setdefault(table_name, [])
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
        if (
            i + 1 < len(tokens)
            and re.match(r"^\d+$", tokens[i])
            and re.match(r"^\d+,\d+$", tokens[i + 1])
        ):
            merged.append(tokens[i] + tokens[i + 1])
            i += 2
        else:
            merged.append(tokens[i])
            i += 1
    return merged


def _fr_float(tokens: list[str]) -> float:
    return float("".join(tokens).replace(",", "."))


def _fr_int(tokens: list[str]) -> int:
    return int("".join(tokens))


def _find_best_split(
        middle: list[str],
        decimal_tok: str,
        price: float,
        contracts: int,
    ) -> tuple[int, float] | None:
    _decimal = re.compile(r"^\d+,\d+$")
    _integer = re.compile(r"^\d+$")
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

        candidates.append(
            {
                "k": k,
                "qty": qty,
                "qty_mad": qty_mad,
                "direct": direct,
                "ratio_clean": ratio_clean,
                "lot_clean": lot_clean,
            }
        )

    if not candidates:
        return None

    direct_hits = [c for c in candidates if c["direct"]]
    if len(direct_hits) == 1:
        c = direct_hits[0]
        return c["qty"], c["qty_mad"]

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


def format_transactions_numbers(line: str) -> dict | None:
    _decimal = re.compile(r"^\d+,\d+$")
    _integer = re.compile(r"^\d+$")

    if "Séance" in line:
        line = line.split("Séance", 1)[0].strip()
        tokens = line.split()
        first_comma_idx = next(
            (i for i, token in enumerate(tokens) if "," in token), None
        )
        if first_comma_idx is not None and first_comma_idx + 1 < len(tokens):
            del tokens[first_comma_idx + 1]

    else:
        tokens = line.split()

    if not tokens:
        return None

    dec_positions = [i for i, t in enumerate(tokens) if _decimal.match(t)]
    if len(dec_positions) < 2:
        return None

    D1, D2 = dec_positions[0], dec_positions[1]
    contract_tokens = tokens[D2 + 1 :]
    if not contract_tokens or not all(_integer.match(t) for t in contract_tokens):
        return None

    contracts = int("".join(contract_tokens))
    j = D1 - 1
    while j >= 0 and _integer.match(tokens[j]):
        j -= 1

    price_tokens = tokens[j + 1 : D1 + 1]
    price = _fr_float(price_tokens)

    asset = " ".join(tokens[: j + 1])
    middle = tokens[D1 + 1 : D2]

    result = _find_best_split(middle, tokens[D2], price, contracts)
    if result is None:
        return {
            "_parse_warning": "no valid split found",
            "asset": asset,
            "price": price,
            "quantity": None,
            "quantity_mad": None,
            "number_of_contracts": contracts,
        }

    qty, qty_mad = result
    return {
        "asset": asset,
        "price": price,
        "quantity": qty,
        "quantity_mad": qty_mad,
        "number_of_contracts": contracts,
    }


def check_numeric_or_status(tok: str) -> bool:
    if tok in ("-", "T", "NT", "S"):
        return True
    return bool(re.match(r"^\d+,\d+$", tok))


def clean_numeric_series(
        series: pd.Series,
        dash_replacement=None,
        empty_to_nan: bool = False,
    ) -> pd.Series:
    cleaned = series.str.replace(" ", "", regex=False).str.replace(
        ",", ".", regex=False
    )
    if empty_to_nan:
        cleaned = cleaned.replace("", np.nan)
    if dash_replacement is not None:
        cleaned = cleaned.replace("-", dash_replacement)
    return pd.to_numeric(cleaned, errors="coerce")


def extract_capital_sector_par(
        line: str, date: pd.DatetimeIndex
    ) -> tuple[str | None, str | None, str | None]:
    tokens = line.split()
    for i, tok in enumerate(tokens):
        if tok in SECTORS and i > 0:
            sector = tok
            par_value = (
                tokens[i - 1] if date > pd.to_datetime("2019-12-06") else tokens[i - 2]
            )
            capital = "".join(
                tokens[: i - 1]
                if date > pd.to_datetime("2019-12-06")
                else tokens[: i - 2]
            )
            return capital, sector, par_value
    return None, None, None


def process_prices(text: str, date: pd.DatetimeIndex) -> pd.DataFrame:
    _OHLC_FULL_COLS = [
        "isin",
        "asset",
        "number_of_shares",
        "sector_abbreviation",
        "par_value",
        "open",
        "close",
        "high",
        "low",
        "best_bid",
        "best_offer",
    ]
    rows: list[list] = []

    for line in text.split("\n"):
        isin_match = re.search(r"MA000001\d{4}", line)
        if not isin_match:
            continue

        isin = isin_match.group()
        capital, sector, par_value = extract_capital_sector_par(line, date)

        tokens = format_numbers(line[isin_match.end() :].strip())

        desig_tokens: list[str] = []
        rest_tokens: list[str] = []
        passed = False
        for tok in tokens:
            if not passed and not check_numeric_or_status(tok):
                desig_tokens.append(tok)
            else:
                passed = True
                rest_tokens.append(tok)

        price_tokens: list[str] = []
        best_bid = None
        best_offer = None

        iter_rest_tokens = iter(rest_tokens)
        for tok in iter_rest_tokens:
            if tok in ("T", "NT", "S"):
                break
            price_tokens.append(tok)

        while len(price_tokens) < 4:
            price_tokens.append(None)

        try:
            best_bid = next(iter_rest_tokens)
        except StopIteration:
            best_bid = None
        try:
            best_offer = next(iter_rest_tokens)
        except StopIteration:
            best_offer = None

        designation = " ".join(desig_tokens)
        row = (
            [isin, designation, capital, sector, par_value]
            + price_tokens[:4]
            + [best_bid, best_offer]
        )
        rows.append(row)

    if not rows:
        return pd.DataFrame(columns=_OHLC_FULL_COLS)

    df = pd.DataFrame(rows, columns=_OHLC_FULL_COLS)
    df["asset"] = df["asset"].replace(NAME_REPLACEMENTS)
    df["isin"] = df["isin"].replace(ISIN_REPLACEMENTS)
    df["asset"] = [
        canonical_asset(isin, name) for isin, name in zip(df["isin"], df["asset"])
    ]
    df = df.loc[~df["asset"].str.startswith(NON_STOCK_PREFIXES)]

    for col in _OHLC_FULL_COLS:
        if col not in ("isin", "asset", "sector_abbreviation"):
            df[col] = clean_numeric_series(df[col].astype(str), dash_replacement=np.nan)

    for col in ("open", "high", "low"):
        df[col] = df[col].fillna(df["close"])

    for col in ("number_of_shares", "par_value"):
        if df[col].notna().any():
            df[col] = df[col].astype("Int64")

    return df


def canonical_asset(isin: str, name: str) -> str:
    if isin in KNOWN_ASSETS and name not in KNOWN_NAMES:
        return KNOWN_ASSETS[isin]
    return name or isin


def process_transactions(text: str, names: frozenset[str] = KNOWN_NAMES) -> pd.DataFrame:
    _TRANSACTIONS_FULL_COLS = [
        "asset",
        "price",
        "quantity",
        "quantity_mad",
        "number_of_contracts",
        "market",
    ]
    _END_TITLE = "TOTAL GENERAL"
    _MARKET_TITLE = {
        "MARCHE CENTRAL": "Central",
        "MARCHE DE BLOCS": "Block",
    }
    _SKIP_TITLE = [
        "OBLIGATIONS",
        "DROITS",
        "TRANSFERTS",
        "OFFRE PUBLIQUE D'ACHAT",
        "OFFRE PUBLIQUE DE VENTE",
        "OFFRE PUBLIQUE DE RETRAIT",
        "APPORTS DE TITRES",
        "INTRODUCTIONS",
        "AUGMENTATION DE CAPITAL EN NUMERAIRE",
        "AUGMENTATION PAR CONVERSION D'OBLIGATIONS",
        "AUGMENTATION PAR APPORT EN NATURE",
        "AUGMENTATION PAR CONVERSION DE DIVIDENDES",
    ]
    if not re.search(r"\d+,\d+", text):
        return pd.DataFrame(columns=_TRANSACTIONS_FULL_COLS)

    rows: list[dict] = []
    market: str | None = None

    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue

        if _END_TITLE in line:
            break

        matched_market = next(
            (m for title, m in _MARKET_TITLE.items() if title in line), None
        )
        if matched_market is not None:
            market = matched_market
            continue

        if any(title in line for title in _SKIP_TITLE):
            market = None
            continue

        if market is None:
            continue

        result = format_transactions_numbers(line)
        if result is None:
            continue

        result.pop("_parse_warning", None)
        result["market"] = market
        rows.append(result)

    if not rows:
        return pd.DataFrame(columns=_TRANSACTIONS_FULL_COLS)

    df = pd.DataFrame(rows)
    df["asset"] = df["asset"].replace(NAME_REPLACEMENTS)
    df = df.loc[df["asset"].isin(names)]

    for col in ("price", "quantity", "quantity_mad", "number_of_contracts"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df[_TRANSACTIONS_FULL_COLS]


def index_key(name: str) -> str:
    text = unicodedata.normalize("NFKD", name.upper().replace(AMPERSAND, AND_WORD))
    return "".join(char for char in text if char.isalnum())


INDEX_KEYS = {index_key(name): name for name in INDEXES}


def canonical_index(name: str) -> tuple[str, bool]:
    name = " ".join(name.upper().split())
    name = INDEX_NAME_CHANGE.get(name, name)
    if index_key(name) in INDEX_KEYS:
        return INDEX_KEYS[index_key(name)], False
    if index_key(f"{INDEX_PREFIX}{name}") in INDEX_KEYS:
        return INDEX_KEYS[index_key(f"{INDEX_PREFIX}{name}")], True
    return name, False


def process_index(text: str) -> pd.DataFrame:
    rows = []
    for line in text.split("\n"):
        pct_match = re.search(r"-?\d+[,\.]\d+\s*%", line)
        if not pct_match:
            continue
        line = line[: pct_match.start()].strip()

        numbered = NUMBERED_INDEX.match(line)
        if numbered:
            name = numbered.group(1)
            value = line[numbered.end() :].strip()
        else:
            value_match = re.search(r"(\d[\d\s]*(?:,\d+)?)$", line)
            if not value_match:
                continue
            name = line[: value_match.start()].strip()
            value = value_match.group(1).strip()

        rows.append([*canonical_index(name), value])

    df = pd.DataFrame(rows, columns=["asset", "prefixed", "close"])
    df = df.loc[df["asset"].isin(INDEXES)]
    if (~df["prefixed"] & df["asset"].isin(SECTOR_INDEXES)).any():
        df = df.loc[~df["prefixed"]]
    df = df.drop(columns=["prefixed"])
    df["close"] = clean_numeric_series(df["close"])
    return df


def pending_keys(engine: Engine, keys: list[str]) -> list[str]:
    with engine.connect() as conn:
        done = set(conn.execute(select(IngestedReport.source_key)).scalars())
    return [k for k in keys if k not in done]


def list_report_keys(raw_path: Path) -> list[str]:
    return sorted(
        path.relative_to(raw_path).as_posix()
        for path in (raw_path / REPORTS_DIR).glob(PDF_PATTERN)
    )


def report_date(key: str) -> dt.date:
    return dt.date.fromisoformat(key.rsplit("/", 1)[-1].split("_")[0])


@logged
def forget_reports(engine: Engine, since: dt.date) -> int:
    with engine.connect() as conn:
        keys = [
            key
            for key in conn.execute(select(IngestedReport.source_key)).scalars()
            if report_date(key) >= since
        ]
    with engine.begin() as conn:
        for model in (BulletinPrice, BulletinTransaction, BulletinIndex):
            conn.execute(delete(model).where(model.date >= since))
        conn.execute(delete(IngestedReport).where(IngestedReport.source_key.in_(keys)))
    return len(keys)


@logged(suppress=True)
def extract_one_pdf(engine: Engine, raw_path: Path, key: str) -> bool:
    date = pd.Timestamp(report_date(key))

    text = get_text(raw_path / key)
    tables_page = get_table_pages(text, TABLE_TITLES_DAILY)

    text_prices = "".join(
        [text[p].replace("\xad", "-") for p in tables_page["PRICES"]]
    )
    text_transactions = "".join(
        [text[p].replace("\xad", "-") for p in tables_page["TRANSACTIONS"]]
    )
    text_index = "".join(
        [text[p].replace("\xad", "-") for p in tables_page["INDEX"]]
    )

    df_prices = process_prices(text_prices, date)
    df_transactions = process_transactions(
        text_transactions, KNOWN_NAMES | set(df_prices["asset"])
    )
    df_index = process_index(text_index)

    df_prices["date"] = date
    df_transactions["date"] = date
    df_index["date"] = date

    with engine.begin() as conn:
        insert_frame(conn, BulletinPrice, df_prices)
        insert_frame(conn, BulletinTransaction, df_transactions)
        insert_frame(conn, BulletinIndex, df_index)
        mark_ingested(conn, IngestedReport, key, report_date=date.date())
    return True


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog=PROG)
    redo = parser.add_mutually_exclusive_group()
    redo.add_argument("--redo-from", type=dt.date.fromisoformat, help=REDO_HELP)
    redo.add_argument(
        "--redo-all",
        action="store_const",
        const=dt.date.min,
        dest="redo_from",
        help=REDO_ALL_HELP,
    )
    return parser.parse_args(argv)


@logged
def main(redo_from: dt.date | None = None) -> int:
    engine = get_engine()
    if redo_from is not None:
        forget_reports(engine, redo_from)
    pending = pending_keys(engine, list_report_keys(RAW_PATH))
    return sum(1 for key in pending if extract_one_pdf(engine, RAW_PATH, key))


if __name__ == "__main__":
    main(parse_args().redo_from)
