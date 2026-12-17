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
