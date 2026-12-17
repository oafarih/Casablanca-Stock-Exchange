import datetime as dt

from sqlalchemy import Double, Engine, cast, func, select

from app.db.models import BulletinIndex, MarketDaily

MASI = "MASI"
DAILY_FIELDS = ("masi", "market_cap", "volume")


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
