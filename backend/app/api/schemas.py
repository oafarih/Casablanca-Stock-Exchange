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


class MarketActivityDay(BaseModel):
    date: dt.date
    advancers: int
    decliners: int
    unchanged: int
    advancing_share: float
    active_share: float
    turnover: float | None


class ConcentrationWeek(BaseModel):
    week: dt.date
    top_share: float | None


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


class Correlation(BaseModel):
    symbol: str
    name: str
    correlation: float
    days: int


class IndexSummary(BaseModel):
    name: str
    group: str
    date: dt.date
    close: float
    day_change: float | None
    month_return: float | None
    ytd_return: float | None
    year_return: float | None


class IndexPoint(BaseModel):
    date: dt.date
    close: float


class IndexHistory(BaseModel):
    name: str
    points: list[IndexPoint]


class IndexPerformance(BaseModel):
    name: str
    group: str
    start_date: dt.date
    end_date: dt.date
    pct_change: float | None


class NewsItem(BaseModel):
    id: str
    url: str
    title: str
    published: dt.date | None
    date_text: str | None
    category: str | None
    author: str | None
    lead: str | None
    image_url: str | None
    tags: list[str]


class NewsPage(BaseModel):
    total: int
    items: list[NewsItem]


class NewsArticleDetail(NewsItem):
    paragraphs: list[str]


class NewsCount(BaseModel):
    name: str
    count: int


class NewsFilters(BaseModel):
    categories: list[NewsCount]
    tags: list[NewsCount]


class SectorRow(BaseModel):
    sector: str
    values: list[float | None]


class SectorGrid(BaseModel):
    dates: list[dt.date]
    rows: list[SectorRow]
