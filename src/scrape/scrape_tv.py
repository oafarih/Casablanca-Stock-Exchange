import time

import pandas as pd
from tvDatafeed import TvDatafeed, Interval

from src.constants import DATA_PATH, DELAY_TV

def tv_get_hist(
        tv: TvDatafeed,
        symbol: str,
        exchange: str,
        interval: Interval,
        n_bars: int,
        max_retries: int = 5,
        wait_seconds: int = 5
    ):
    for attempt in range(max_retries):
        try:
            df = tv.get_hist(symbol=symbol, exchange=exchange, interval=interval, n_bars=n_bars)
            if df is not None:
                required_columns = ['open', 'high', 'low', 'close', 'volume']
                if not df.empty:
                    for col in required_columns:
                        if col in df.columns:
                            df[col] = pd.to_numeric(df[col], errors='coerce')
                    df = df.dropna(subset=required_columns)
                return df
        except Exception as e:
            print(
                f"tv.get_hist() exception for symbol={symbol}, exchange={exchange},"
                f" attempt {attempt+1}/{max_retries}: {e}\nRetrying in {wait_seconds} seconds..."
            )
            time.sleep(wait_seconds)
            continue

        print(
            f"tv.get_hist() returned None for symbol={symbol} exchange={exchange}, "
            f"attempt {attempt+1}/{max_retries}. Retrying in {wait_seconds} seconds..."
        )
        time.sleep(wait_seconds)
    print(
        f"tv.get_hist() repeatedly failed for symbol={symbol}, exchange={exchange}. Giving up."
    )
    return None

def main():
    data_path = DATA_PATH / "raw" / "ohlcv"
    col_rename = {
        'datetime': 'Time',
        'open': 'Open',
        'high': 'High',
        'low': 'Low',
        'close': 'Close',
        'volume': 'Volume'
    }

    tv = TvDatafeed()
    stock_path = data_path / "stocks"
    index_path = data_path / "indices"
    stock_path.mkdir(parents=True, exist_ok=True)
    index_path.mkdir(parents=True, exist_ok=True)
    df_info = pd.read_csv(data_path / "info.csv")

    for info in df_info.to_dict(orient='records'):
        exchange = info["Exchange"]
        symbol = info["Symbol"]
        type_ = info["Type"]
        print(info["Asset"])
        if type_ == 'Stock':
            symbol_path = stock_path / f'{symbol}.csv'
        elif type_ == 'Index':
            symbol_path = index_path / f'{symbol}.csv'
        else:
            continue

        if symbol_path.exists():
            old_df = pd.read_csv(symbol_path)
            old_df['Time'] = pd.to_datetime(old_df['Time']).dt.date
            latest_date = old_df['Time'].max()
            today = pd.to_datetime('today').date()
            n_bars = max((today - latest_date).days, 1)
            new_df = tv_get_hist(tv, symbol=symbol, exchange=exchange, interval=Interval.in_daily, n_bars=n_bars)
            if new_df is None or new_df.empty:
                print(f"Failed to retrieve data for {symbol} after several retries. Skipping.")
                continue
            if 'symbol' in new_df.columns:
                new_df = new_df.reset_index().drop(columns='symbol')
            else:
                new_df = new_df.reset_index()
            new_df = new_df.rename(columns=col_rename)
            new_df['Time'] = pd.to_datetime(new_df['Time']).dt.date
            combined_df = pd.concat([old_df, new_df], ignore_index=True)
            combined_df = combined_df.drop_duplicates(subset=['Time'])
            combined_df = combined_df.sort_values('Time')
            combined_df.to_csv(symbol_path, index=False)
            time.sleep(DELAY_TV)
        else:
            df = tv_get_hist(tv, symbol=symbol, exchange=exchange, interval=Interval.in_daily, n_bars=5000)
            if df is None or df.empty:
                print(f"Failed to retrieve data for {symbol} after several retries. Skipping.")
                continue
            if 'symbol' in df.columns:
                df = df.reset_index().drop(columns='symbol')
            else:
                df = df.reset_index()
            df = df.rename(columns=col_rename)
            df['Time'] = pd.to_datetime(df['Time']).dt.date
            df.drop_duplicates(subset=['Time'], inplace=True)
            df = df.sort_values('Time')
            df.to_csv(symbol_path, index=False)
            time.sleep(DELAY_TV)

if __name__ == "__main__":
    main()
