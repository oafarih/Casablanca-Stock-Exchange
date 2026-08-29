import io
import logging
import re

import duckdb
import numpy as np
import pandas as pd
import pdfplumber

from src.constants import (
    ASSETS,
    BUCKET_EXTRACTED,
    BUCKET_SCRAPED,
    INDEXES,
    ISIN_CHANGE,
    NAME_CHANGE,
    ROOT_PATH,
    SECTORS,
    TABLE_TITLES_DAILY,
)
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import (
    already_ingested as warehouse_already_ingested,
)
from src.storage.warehouse import (
    ensure_ingested_table,
    mark_ingested,
    pull_warehouse,
    push_warehouse,
)

WAREHOUSE_NAME = "daily_bulletins"
FACT_ASSET_OHLC = "fact_asset_ohlc"
FACT_ASSET_TRANSACTIONS = "fact_asset_transactions"
FACT_INDEX_CLOSE = "fact_index_close"
INGESTED_DAILY_TABLE = "_ingested_daily"
DAILY_BULLETINS_PREFIX = "daily_bulletins/"

logger = logging.getLogger(__name__)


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


def process_asset_ohlc(text: str, date: pd.DatetimeIndex) -> pd.DataFrame:
    _OHLC_FULL_COLS = [
        "ISIN",
        "Asset",
        "Number_of_Shares",
        "Sector_Abbreviation",
        "Par_Value",
        "Open",
        "Close",
        "High",
        "Low",
        "Best_Bid",
        "Best_Offer",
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
    df["Asset"] = df["Asset"].replace(NAME_CHANGE)
    df["ISIN"] = df["ISIN"].replace(ISIN_CHANGE)

    if ASSETS:
        df = df.loc[df["ISIN"].isin(ASSETS.keys())]

    df["Asset"] = df.apply(
        lambda row: (
            ASSETS[row["ISIN"]]
            if (row["Asset"] == "" or row["Asset"] not in ASSETS.values())
            and row["ISIN"] in ASSETS
            else row["Asset"]
        ),
        axis=1,
    )

    for col in _OHLC_FULL_COLS:
        if col not in ("ISIN", "Asset", "Sector_Abbreviation"):
            df[col] = clean_numeric_series(df[col].astype(str), dash_replacement=np.nan)

    for col in ("Open", "High", "Low"):
        df[col] = df[col].fillna(df["Close"])

    for col in ("Number_of_Shares", "Par_Value"):
        if df[col].notna().any():
            df[col] = df[col].astype("Int64")

    return df


def process_asset_transactions(text: str) -> pd.DataFrame:
    _TRANSACTIONS_FULL_COLS = [
        "Asset",
        "Price",
        "Quantity",
        "Quantity_MAD",
        "Number_of_Contracts",
        "Market",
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
    warnings_list: list[tuple[str, str]] = []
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

        warn = result.pop("_parse_warning", None)
        result["Market"] = market
        rows.append(result)
        if warn:
            warnings_list.append((result.get("Asset", "?"), warn))

    for asset, warn in warnings_list:
        logger.warning(f"{asset}: {warn}")

    if not rows:
        return pd.DataFrame(columns=_TRANSACTIONS_FULL_COLS)

    df = pd.DataFrame(rows)
    df["Asset"] = df["Asset"].replace(NAME_CHANGE)

    if ASSETS:
        df = df.loc[df["Asset"].isin(ASSETS.values())]

    for col in ("Price", "Quantity", "Quantity_MAD", "Number_of_Contracts"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df[_TRANSACTIONS_FULL_COLS]


def process_index_close(text: str) -> pd.DataFrame:
    rows = []
    for line in text.split("\n"):
        if not line.strip().startswith("MASI"):
            continue

        pct_match = re.search(r"-?\d+[,\.]\d+\s*%", line)
        if not pct_match:
            continue
        line = line[: pct_match.start()].strip()

        if re.match(r"^MASI 20\b", line):
            name = "MASI 20"
            value = line[len("MASI 20") :].strip()
        else:
            value_match = re.search(r"(\d[\d\s]*(?:,\d+)?)$", line)
            if not value_match:
                continue
            name = line[: value_match.start()].strip()
            value = value_match.group(1).strip()

        rows.append([name, value])

    df = pd.DataFrame(rows, columns=["Asset", "Close"])
    df["Asset"] = df["Asset"].apply(lambda x: x.upper())
    df = df.loc[df["Asset"].isin(INDEXES)]
    df["Close"] = clean_numeric_series(df["Close"])
    return df


def ensure_tables(con) -> None:
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {FACT_ASSET_OHLC} (
            ISIN VARCHAR,
            Asset VARCHAR,
            Number_of_Shares BIGINT,
            Sector_Abbreviation VARCHAR,
            Par_Value BIGINT,
            Open DOUBLE,
            Close DOUBLE,
            High DOUBLE,
            Low DOUBLE,
            Best_Bid DOUBLE,
            Best_Offer DOUBLE,
            Date DATE
        )
    """)
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {FACT_ASSET_TRANSACTIONS} (
            Asset VARCHAR,
            Price DOUBLE,
            Quantity DOUBLE,
            Quantity_MAD DOUBLE,
            Number_of_Contracts DOUBLE,
            Market VARCHAR,
            Date DATE
        )
    """)
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {FACT_INDEX_CLOSE} (
            Asset VARCHAR,
            Close DOUBLE,
            Date DATE
        )
    """)
    ensure_ingested_table(con, INGESTED_DAILY_TABLE, {"report_date": "DATE"})


def already_ingested(con, source_key: str) -> bool:
    return warehouse_already_ingested(con, INGESTED_DAILY_TABLE, source_key)


def list_daily_pdf_keys(client) -> list[str]:
    keys: list[str] = []
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(
        Bucket=BUCKET_SCRAPED, Prefix=DAILY_BULLETINS_PREFIX
    ):
        for obj in page.get("Contents", []):
            if obj["Key"].endswith(".pdf"):
                keys.append(obj["Key"])
    return sorted(keys)


def extract_one_pdf(con, client, key: str) -> None:
    date_str = key.rsplit("/", 1)[-1].split("_")[0]
    date = pd.to_datetime(date_str)

    pdf_bytes = client.get_object(Bucket=BUCKET_SCRAPED, Key=key)["Body"].read()
    text = get_text(io.BytesIO(pdf_bytes))
    tables_page = get_table_pages(text, TABLE_TITLES_DAILY)

    text_asset_ohlc = "".join(
        [text[p].replace("\xad", "-") for p in tables_page["ASSET_OHLC"]]
    )
    text_asset_transactions = "".join(
        [text[p].replace("\xad", "-") for p in tables_page["ASSET_TRANSACTIONS"]]
    )
    text_index_close = "".join(
        [text[p].replace("\xad", "-") for p in tables_page["INDEX_PRICE"]]
    )

    df_asset_ohlc = process_asset_ohlc(text_asset_ohlc, date)
    df_asset_transactions = process_asset_transactions(text_asset_transactions)
    df_index_close = process_index_close(text_index_close)

    df_asset_ohlc["Date"] = date
    df_asset_transactions["Date"] = date
    df_index_close["Date"] = date

    con.execute(f"INSERT INTO {FACT_ASSET_OHLC} SELECT * FROM df_asset_ohlc")
    con.execute(
        f"INSERT INTO {FACT_ASSET_TRANSACTIONS} SELECT * FROM df_asset_transactions"
    )
    con.execute(f"INSERT INTO {FACT_INDEX_CLOSE} SELECT * FROM df_index_close")
    mark_ingested(con, INGESTED_DAILY_TABLE, key, report_date=date.date())


def main() -> None:
    setup_logging("extract_daily")
    client = get_client()
    pull_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)

    con = duckdb.connect(
        str(ROOT_PATH / "data" / "warehouse" / f"{WAREHOUSE_NAME}.duckdb")
    )
    ensure_tables(con)

    keys = list_daily_pdf_keys(client)
    pending = [k for k in keys if not already_ingested(con, k)]
    logger.info(
        f"{len(keys)} daily PDF(s) in {BUCKET_SCRAPED}/{DAILY_BULLETINS_PREFIX}, "
        f"{len(pending)} pending extraction."
    )

    ingested = 0
    for key in pending:
        try:
            extract_one_pdf(con, client, key)
            logger.info(f"Extracted {key}")
            ingested += 1
        except Exception:
            logger.exception(f"Failed to extract {key}")

    con.close()

    if ingested:
        push_warehouse(client, WAREHOUSE_NAME, BUCKET_EXTRACTED)
    else:
        logger.info("Nothing new — warehouse file not re-uploaded.")


if __name__ == "__main__":
    main()
