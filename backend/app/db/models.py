import datetime as dt
from datetime import date, datetime

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Date,
    DateTime,
    Double,
    Index,
    String,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Asset(Base):
    __tablename__ = "assets"

    symbol: Mapped[str] = mapped_column(String, primary_key=True)
    asset: Mapped[str] = mapped_column(String)
    type: Mapped[str] = mapped_column(String)
    exchange: Mapped[str | None] = mapped_column(String)
    sector: Mapped[str | None] = mapped_column(String)
    sector_abbreviation: Mapped[str | None] = mapped_column(String)


class BulletinPrice(Base):
    __tablename__ = "bulletin_prices"
    __table_args__ = (Index("ix_bulletin_prices_asset_date", "asset", "date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    isin: Mapped[str | None] = mapped_column(String)
    asset: Mapped[str] = mapped_column(String)
    number_of_shares: Mapped[int | None] = mapped_column(BigInteger)
    sector_abbreviation: Mapped[str | None] = mapped_column(String)
    par_value: Mapped[int | None] = mapped_column(BigInteger)
    open: Mapped[float | None] = mapped_column(Double)
    close: Mapped[float | None] = mapped_column(Double)
    high: Mapped[float | None] = mapped_column(Double)
    low: Mapped[float | None] = mapped_column(Double)
    best_bid: Mapped[float | None] = mapped_column(Double)
    best_offer: Mapped[float | None] = mapped_column(Double)


class BulletinTransaction(Base):
    __tablename__ = "bulletin_transactions"
    __table_args__ = (Index("ix_bulletin_transactions_asset_date", "asset", "date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    asset: Mapped[str] = mapped_column(String)
    price: Mapped[float | None] = mapped_column(Double)
    quantity: Mapped[float | None] = mapped_column(Double)
    quantity_mad: Mapped[float | None] = mapped_column(Double)
    number_of_contracts: Mapped[float | None] = mapped_column(Double)
    market: Mapped[str | None] = mapped_column(String)


class BulletinIndex(Base):
    __tablename__ = "bulletin_index"
    __table_args__ = (Index("ix_bulletin_index_asset_date", "asset", "date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    asset: Mapped[str] = mapped_column(String)
    close: Mapped[float | None] = mapped_column(Double)


class IngestedReport(Base):
    __tablename__ = "ingested_reports"

    source_key: Mapped[str] = mapped_column(String, primary_key=True)
    report_date: Mapped[date | None] = mapped_column(Date)
    ingested_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class MarketDaily(Base):
    __tablename__ = "market_daily"
    __table_args__ = (Index("ix_market_daily_asset_date", "asset", "date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    asset: Mapped[str] = mapped_column(String)
    symbol: Mapped[str | None] = mapped_column(String)
    sector: Mapped[str | None] = mapped_column(String)
    sector_abbreviation: Mapped[str | None] = mapped_column(String)
    open: Mapped[float | None] = mapped_column(Double)
    high: Mapped[float | None] = mapped_column(Double)
    low: Mapped[float | None] = mapped_column(Double)
    close: Mapped[float | None] = mapped_column(Double)
    volume: Mapped[float | None] = mapped_column(Double)
    best_bid: Mapped[float | None] = mapped_column(Double)
    best_offer: Mapped[float | None] = mapped_column(Double)
    mad: Mapped[int | None] = mapped_column(BigInteger)
    transactions: Mapped[int | None] = mapped_column(BigInteger)
    price_discoveries: Mapped[int | None] = mapped_column(BigInteger)
    market_capitalization: Mapped[float | None] = mapped_column(Double)
    turnover_ratio: Mapped[float | None] = mapped_column(Double)
    market_cap_dominance: Mapped[float | None] = mapped_column(Double)
    volume_dominance: Mapped[float | None] = mapped_column(Double)
    bid_offer_spread: Mapped[float | None] = mapped_column(Double)
    close_offer_spread: Mapped[float | None] = mapped_column(Double)
    close_bid_spread: Mapped[float | None] = mapped_column(Double)
    pct_change: Mapped[float | None] = mapped_column(Double)


class MarketOrder(Base):
    __tablename__ = "market_orders"
    __table_args__ = (Index("ix_market_orders_asset_date", "asset", "date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    asset: Mapped[str] = mapped_column(String)
    price: Mapped[float | None] = mapped_column(Double)
    quantity: Mapped[float | None] = mapped_column(Double)
    quantity_mad: Mapped[float | None] = mapped_column(Double)
    number_of_contracts: Mapped[float | None] = mapped_column(Double)
    market: Mapped[str | None] = mapped_column(String)


class CorporateAction(Base):
    __tablename__ = "corporate_actions"
    __table_args__ = (Index("ix_corporate_actions_asset_date", "asset", "date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    asset: Mapped[str] = mapped_column(String)
    symbol: Mapped[str | None] = mapped_column(String)
    current_asset: Mapped[str] = mapped_column(String)
    current_symbol: Mapped[str | None] = mapped_column(String)
    event_type: Mapped[str] = mapped_column(String)
    related_date: Mapped[dt.date | None] = mapped_column(Date)
    previous_date: Mapped[dt.date | None] = mapped_column(Date)
    par_value_before: Mapped[float | None] = mapped_column(Double)
    par_value_after: Mapped[float | None] = mapped_column(Double)
    shares_before: Mapped[float | None] = mapped_column(Double)
    shares_after: Mapped[float | None] = mapped_column(Double)
    close_before: Mapped[float | None] = mapped_column(Double)
    close_after: Mapped[float | None] = mapped_column(Double)
    share_ratio: Mapped[float | None] = mapped_column(Double)
    price_factor: Mapped[float | None] = mapped_column(Double)
    reverted: Mapped[bool | None]
    description: Mapped[str] = mapped_column(String)


class NewsArticle(Base):
    __tablename__ = "news_articles"

    url: Mapped[str] = mapped_column(String, primary_key=True)
    category: Mapped[str | None] = mapped_column(String)
    title: Mapped[str | None] = mapped_column(String)
    date: Mapped[str | None] = mapped_column(String)
    lead: Mapped[str | None] = mapped_column(String)
    body: Mapped[str | None] = mapped_column(String)
    image_url: Mapped[str | None] = mapped_column(String)
    tags: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    title_listing: Mapped[str | None] = mapped_column(String)
    date_listing: Mapped[str | None] = mapped_column(String)
    author_listing: Mapped[str | None] = mapped_column(String)
    excerpt_listing: Mapped[str | None] = mapped_column(String)
    error: Mapped[str | None] = mapped_column(String)


class IngestedArticle(Base):
    __tablename__ = "ingested_articles"

    source_key: Mapped[str] = mapped_column(String, primary_key=True)
    ingested_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Holiday(Base):
    __tablename__ = "holidays"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    label: Mapped[str | None] = mapped_column(String)
    nature: Mapped[str | None] = mapped_column(String)
    is_confirmed: Mapped[bool | None]
    scraped_at: Mapped[datetime | None] = mapped_column(DateTime)
