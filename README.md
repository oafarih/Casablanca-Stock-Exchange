# Casablanca Stock Exchange — data toolkit

Python utilities to collect and normalize market data for **Bourse de Casablanca** (Casablanca Stock Exchange): official daily and monthly PDF bulletins from the exchange’s media site, structured CSV extracts, and optional daily OHLCV history via TradingView.

---

## What this project does

| Stage | Role |
|--------|------|
| **Download PDFs** | Fetches official French daily bulletins (`BCFR_YYYYMMDD`) and monthly statistic reports from [Casablanca Bourse media](https://media.casablanca-bourse.com/). |
| **Extract tables** | Parses those PDFs with `pdfplumber` and writes clean CSVs (prices, volumes, indices, sectors, segments, etc.). |
| **TradingView OHLCV** *(optional)* | Pulls daily bars for listed symbols and indices using [`tvdatafeed`](https://github.com/rongardF/tvdatafeed), driven by a local `info.csv` manifest. |

The codebase encodes the exchange’s naming conventions (listed companies, MASI family indices, sectors, segments) in `src/constants.py` so parsers can validate and align rows with official terminology.

---

## Project layout

The `data/` directory is **gitignored**; create it locally. Typical layout after running the tools:

```
data/
├── raw/
│   ├── daily/          # *_daily_report.pdf
│   └── monthly/        # *_monthly_report.pdf
├── extracted/
│   ├── daily/          # per-report folders → asset_ohlc.csv, asset_transactions.csv, index_close.csv
│   └── monthly/        # masi_price, index_ohlc, sector_volume, etc.
└── ohlcv/
    ├── info.csv        # columns: exchange, symbol, type (Stock|Index), label — used by scrape_tv
    ├── stocks/
    └── indices/
```

Paths are defined in `src/constants.py` (`DATA_PATH` → `data/` at the repo root).

---

## Usage

### 1. Download official PDFs (`src/scrape/scrape_cse.py`)

- **Daily**: attempts weekdays from the **first day of the current month** through today (skips weekends).
- **Monthly**: walks months up to the latest completed report month and tries several URL patterns the site has used over time.

When executed as a script, it runs **both** daily and monthly download routines in sequence. You can also import `main(timeframe="daily")` or `main(timeframe="monthly")` from another module.

```bash
python -m src.scrape.scrape_cse
```

PDFs are saved under `data/raw/daily/` and `data/raw/monthly/`. Existing files are skipped.

### 2. Extract CSVs from PDFs

**Daily bulletins** → `data/extracted/daily/<pdf_stem>/`:

```bash
python -m src.extract.extract_daily
```

**Monthly reports** → `data/extracted/monthly/<pdf_stem>/`:

```bash
python -m src.extract.extract_monthly
```

Each script processes every `*.pdf` in the corresponding `data/raw/...` folder and **skips** dates that already have an output directory.

### 3. Optional: TradingView daily bars (`src/scrape/scrape_tv.py`)

1. Add `data/ohlcv/info.csv` with the symbols you need (exchange, symbol, type, human-readable name).
2. Run:

```bash
python -m src.scrape.scrape_tv
```

First run requests a long history (`n_bars=5000`); later runs append only new trading days per symbol.

---

## Design notes

- **French PDF quirks**: Section titles are matched in normalized form (including duplicated-letter artifacts that sometimes appear in extracted text), so parsers stay robust across bulletin versions.
- **TLS**: The CSE downloader may use `verify=False` for HTTPS in line with common scraping setups; tighten this if you pin certificates in your environment.
- **Rate limiting**: `DELAY_CSE` and `DELAY_TV` in `src/constants.py` throttle requests between downloads and TradingView calls.
