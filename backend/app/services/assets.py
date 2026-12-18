import datetime as dt

from sqlalchemy import Double, Engine, cast, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import aliased

from app.db.models import MarketDaily, MarketOrder
from app.services.market import latest_change

PERCENT = 100
PROFILE_BINS = 20
DETAIL_FIELDS = ("close", "market_cap", "traded_value")
CORRELATION_TOP = 10
MIN_COMMON_DAYS = 20


def list_assets(engine: Engine) -> list[dict]:
    latest = (
        select(
            MarketDaily.symbol,
            MarketDaily.asset.label("name"),
            MarketDaily.sector,
            MarketDaily.date,
            MarketDaily.close,
            (MarketDaily.pct_change * PERCENT).label("pct_change"),
            MarketDaily.market_capitalization.label("market_cap"),
            cast(MarketDaily.mad, Double).label("traded_value"),
        )
        .where(MarketDaily.symbol.is_not(None))
        .ext(distinct_on(MarketDaily.symbol))
        .order_by(MarketDaily.symbol, MarketDaily.date.desc())
        .subquery()
    )
    last_day = select(func.max(MarketDaily.date)).scalar_subquery()
    query = select(latest, (latest.c.date == last_day).label("listed")).order_by(
        latest.c.market_cap.desc().nulls_last(), latest.c.symbol
    )
    with engine.connect() as conn:
        return [dict(row._mapping) for row in conn.execute(query)]


def asset_daily(
        engine: Engine,
        symbol: str,
        start: dt.date | None = None,
        end: dt.date | None = None,
    ) -> list[dict]:
    query = (
        select(
            MarketDaily.date,
            MarketDaily.asset.label("name"),
            MarketDaily.sector,
            MarketDaily.open,
            MarketDaily.high,
            MarketDaily.low,
            MarketDaily.close,
            MarketDaily.volume.label("shares_traded"),
            cast(MarketDaily.mad, Double).label("traded_value"),
            MarketDaily.transactions,
            MarketDaily.market_capitalization.label("market_cap"),
            (MarketDaily.market_cap_dominance * PERCENT).label("market_weight"),
        )
        .where(MarketDaily.symbol == symbol)
        .order_by(MarketDaily.date)
    )
    if start is not None:
        query = query.where(MarketDaily.date >= start)
    if end is not None:
        query = query.where(MarketDaily.date <= end)
    with engine.connect() as conn:
        return [dict(row._mapping) for row in conn.execute(query)]


def asset_detail(engine: Engine, symbol: str) -> dict | None:
    rows = asset_daily(engine, symbol)
    if not rows:
        return None
    with engine.connect() as conn:
        last_day = conn.execute(select(func.max(MarketDaily.date))).scalar_one()
    latest = rows[-1]
    return {
        "symbol": symbol,
        "name": latest["name"],
        "sector": latest["sector"],
        "first_date": rows[0]["date"],
        "date": latest["date"],
        "listed": latest["date"] == last_day,
        "market_weight": latest["market_weight"],
        **{field: latest_change(rows, field) for field in DETAIL_FIELDS},
    }


def _asset_names(symbol: str):
    return select(MarketDaily.asset).where(MarketDaily.symbol == symbol).distinct()


def symbol_exists(engine: Engine, symbol: str) -> bool:
    query = select(MarketDaily.id).where(MarketDaily.symbol == symbol).limit(1)
    with engine.connect() as conn:
        return conn.execute(query).first() is not None


def asset_trades(engine: Engine, symbol: str, day: dt.date | None = None) -> dict | None:
    if not symbol_exists(engine, symbol):
        return None
    in_asset = MarketOrder.asset.in_(_asset_names(symbol))
    with engine.connect() as conn:
        if day is None:
            day = conn.execute(select(func.max(MarketOrder.date)).where(in_asset)).scalar_one()
        query = (
            select(
                MarketOrder.market,
                MarketOrder.price,
                MarketOrder.quantity,
                MarketOrder.quantity_mad.label("value"),
                MarketOrder.number_of_contracts.label("contracts"),
            )
            .where(in_asset, MarketOrder.date == day)
            .order_by(MarketOrder.market, MarketOrder.price)
        )
        trades = [dict(row._mapping) for row in conn.execute(query)] if day else []
    return {"date": day, "trades": trades}


def volume_profile(
        engine: Engine,
        symbol: str,
        start: dt.date | None = None,
        end: dt.date | None = None,
        bins: int = PROFILE_BINS,
    ) -> list[dict] | None:
    if not symbol_exists(engine, symbol):
        return None
    conditions = [
        MarketOrder.asset.in_(_asset_names(symbol)),
        MarketOrder.price.is_not(None),
        MarketOrder.quantity_mad.is_not(None),
    ]
    if start is not None:
        conditions.append(MarketOrder.date >= start)
    if end is not None:
        conditions.append(MarketOrder.date <= end)
    with engine.connect() as conn:
        low, high = conn.execute(
            select(func.min(MarketOrder.price), func.max(MarketOrder.price)).where(*conditions)
        ).one()
        if low is None:
            return []
        width = (high - low) / bins or 1.0
        bucket = func.least(func.floor((MarketOrder.price - low) / width), bins - 1)
        totals = dict(
            conn.execute(
                select(cast(bucket, Double), func.sum(MarketOrder.quantity_mad))
                .where(*conditions)
                .group_by(bucket)
            ).all()
        )
    count = bins if high > low else 1
    return [
        {
            "low": low + index * width,
            "high": low + (index + 1) * width if high > low else high,
            "traded_value": totals.get(float(index), 0.0),
        }
        for index in range(count)
    ]


def asset_correlations(
        engine: Engine,
        symbol: str,
        start: dt.date | None = None,
        end: dt.date | None = None,
        top: int = CORRELATION_TOP,
    ) -> list[dict] | None:
    if not symbol_exists(engine, symbol):
        return None
    mine = aliased(MarketDaily)
    other = aliased(MarketDaily)
    conditions = [
        mine.symbol == symbol,
        other.symbol.is_not(None),
        other.symbol != symbol,
        mine.pct_change.is_not(None),
        other.pct_change.is_not(None),
    ]
    if start is not None:
        conditions.append(mine.date >= start)
    if end is not None:
        conditions.append(mine.date <= end)
    correlation = func.corr(mine.pct_change, other.pct_change)
    query = (
        select(
            other.symbol,
            func.max(other.asset).label("name"),
            correlation.label("correlation"),
            func.count().label("days"),
        )
        .select_from(mine)
        .join(other, other.date == mine.date)
        .where(*conditions)
        .group_by(other.symbol)
        .having(func.count() >= MIN_COMMON_DAYS, correlation.is_not(None))
        .order_by(correlation.desc(), other.symbol)
    )
    with engine.connect() as conn:
        rows = [dict(row._mapping) for row in conn.execute(query)]
    if len(rows) <= 2 * top:
        return rows
    return rows[:top] + rows[-top:]
