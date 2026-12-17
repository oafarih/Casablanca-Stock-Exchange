import datetime as dt

from pydantic import BaseModel


class MarketDay(BaseModel):
    date: dt.date
    masi: float | None
    market_cap: float | None
    volume: float | None


class Change(BaseModel):
    date: dt.date
    value: float
    previous: float | None
    pct_change: float | None


class Overview(BaseModel):
    date: dt.date
    masi: Change | None
    market_cap: Change | None
    volume: Change | None


class AssetSummary(BaseModel):
    symbol: str
    name: str
    sector: str | None
    date: dt.date
    close: float | None
    pct_change: float | None
    market_cap: float | None
    traded_value: float | None
    listed: bool


class AssetDetail(BaseModel):
    symbol: str
    name: str
    sector: str | None
    first_date: dt.date
    date: dt.date
    listed: bool
    market_weight: float | None
    close: Change | None
    market_cap: Change | None
    traded_value: Change | None


class AssetDay(BaseModel):
    date: dt.date
    open: float | None
    high: float | None
    low: float | None
    close: float | None
    shares_traded: float | None
    traded_value: float | None
    transactions: int | None
    market_cap: float | None
    market_weight: float | None


class Trade(BaseModel):
    market: str | None
    price: float | None
    quantity: float | None
    value: float | None
    contracts: float | None


class AssetTrades(BaseModel):
    date: dt.date | None
    trades: list[Trade]


class PriceBin(BaseModel):
    low: float
    high: float
    traded_value: float
