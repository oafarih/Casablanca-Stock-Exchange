import datetime as dt

from sqlalchemy import Date, Double, Engine, cast, func, select

from app.db.models import BulletinIndex, MarketDaily

MASI = "MASI"
DAILY_FIELDS = ("masi", "market_cap", "volume")
PERCENT = 100
ACTIVE_VALUE = 100_000
TOP_ASSETS = 5
WEEK = "week"


def daily_market(
        engine: Engine,
        start: dt.date | None = None,
        end: dt.date | None = None,
    ) -> list[dict]:
    totals = (
        select(
            MarketDaily.date,
            cast(func.sum(MarketDaily.market_capitalization), Double).label("market_cap"),
            cast(func.sum(MarketDaily.mad), Double).label("volume"),
        )
        .group_by(MarketDaily.date)
        .subquery()
    )
    masi = (
        select(BulletinIndex.date, func.max(BulletinIndex.close).label("masi"))
        .where(BulletinIndex.asset == MASI)
        .group_by(BulletinIndex.date)
        .subquery()
    )
    day = func.coalesce(totals.c.date, masi.c.date)
    query = (
        select(day.label("date"), masi.c.masi, totals.c.market_cap, totals.c.volume)
        .select_from(totals.join(masi, totals.c.date == masi.c.date, full=True))
        .order_by(day)
    )
    if start is not None:
        query = query.where(day >= start)
    if end is not None:
        query = query.where(day <= end)
    with engine.connect() as conn:
        return [dict(row._mapping) for row in conn.execute(query)]


def latest_change(rows: list[dict], field: str) -> dict | None:
    values = [(row["date"], row[field]) for row in rows if row[field] is not None]
    if not values:
        return None
    date, value = values[-1]
    previous = values[-2][1] if len(values) > 1 else None
    pct_change = (value - previous) / previous * 100 if previous else None
    return {"date": date, "value": value, "previous": previous, "pct_change": pct_change}


def overview(engine: Engine) -> dict | None:
    rows = daily_market(engine)
    if not rows:
        return None
    return {
        "date": rows[-1]["date"],
        **{field: latest_change(rows, field) for field in DAILY_FIELDS},
    }


def _in_range(query, column, start: dt.date | None, end: dt.date | None):
    if start is not None:
        query = query.where(column >= start)
    if end is not None:
        query = query.where(column <= end)
    return query


def market_activity(
        engine: Engine,
        start: dt.date | None = None,
        end: dt.date | None = None,
    ) -> list[dict]:
    stocks = func.count()
    traded = cast(func.sum(MarketDaily.mad), Double)
    market_cap = func.sum(MarketDaily.market_capitalization)
    query = (
        select(
            MarketDaily.date,
            stocks.filter(MarketDaily.pct_change > 0).label("advancers"),
            stocks.filter(MarketDaily.pct_change < 0).label("decliners"),
            stocks.filter(MarketDaily.pct_change == 0).label("unchanged"),
            (stocks.filter(MarketDaily.pct_change > 0) * float(PERCENT) / stocks).label("advancing_share"),
            (stocks.filter(MarketDaily.mad > ACTIVE_VALUE) * float(PERCENT) / stocks).label("active_share"),
            (traded * PERCENT / func.nullif(market_cap, 0)).label("turnover"),
        )
        .group_by(MarketDaily.date)
        .order_by(MarketDaily.date)
    )
    with engine.connect() as conn:
        return [dict(row._mapping) for row in conn.execute(_in_range(query, MarketDaily.date, start, end))]


def concentration(
        engine: Engine,
        start: dt.date | None = None,
        end: dt.date | None = None,
        top: int = TOP_ASSETS,
    ) -> list[dict]:
    week = cast(func.date_trunc(WEEK, MarketDaily.date), Date)
    weekly = _in_range(
        select(
            week.label("week"),
            MarketDaily.asset,
            cast(func.sum(MarketDaily.mad), Double).label("traded"),
            func.max(MarketDaily.market_capitalization).label("market_cap"),
        ).group_by(week, MarketDaily.asset),
        MarketDaily.date,
        start,
        end,
    ).subquery()
    rank = (
        func.row_number()
        .over(partition_by=weekly.c.week, order_by=weekly.c.market_cap.desc().nulls_last())
        .label("rank")
    )
    ranked = select(weekly, rank).subquery()
    top_traded = func.sum(ranked.c.traded).filter(ranked.c.rank <= top)
    query = (
        select(
            ranked.c.week,
            (top_traded * PERCENT / func.nullif(func.sum(ranked.c.traded), 0)).label("top_share"),
        )
        .group_by(ranked.c.week)
        .order_by(ranked.c.week)
    )
    with engine.connect() as conn:
        return [dict(row._mapping) for row in conn.execute(query)]
