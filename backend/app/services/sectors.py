import datetime as dt

from sqlalchemy import Double, Engine, cast, func, select

from app.db.models import MarketDaily

PERCENT = 100
SESSIONS = 30
PERIOD_SESSIONS = {"1d": 1, "5d": 5}
PERIOD_UNITS = {"mtd": "month", "ytd": "year"}
PERIODS = (*PERIOD_SESSIONS, *PERIOD_UNITS)
WEIGHTINGS = ("equal", "market_cap")
LOOKBACK_DAYS = 15
SHARE_COLUMNS = {
    "market_cap": MarketDaily.market_capitalization,
    "traded_value": cast(MarketDaily.mad, Double),
}


def _session_dates(conn, sessions: int) -> list[dt.date]:
    query = select(MarketDaily.date).distinct().order_by(MarketDaily.date.desc()).limit(sessions)
    return sorted(conn.execute(query).scalars())


def _sector_order(conn, day: dt.date) -> list[str]:
    market_cap = func.sum(MarketDaily.market_capitalization)
    query = (
        select(MarketDaily.sector)
        .where(MarketDaily.date == day, MarketDaily.sector.is_not(None))
        .group_by(MarketDaily.sector)
        .order_by(market_cap.desc().nulls_last(), MarketDaily.sector)
    )
    return list(conn.execute(query).scalars())


def _grid(conn, dates: list[dt.date], values) -> dict:
    if not dates:
        return {"dates": [], "rows": []}
    cells = {(row.sector, row.date): row.value for row in conn.execute(values)}
    order = _sector_order(conn, dates[-1])
    order += sorted({sector for sector, _ in cells} - set(order))
    return {
        "dates": dates,
        "rows": [{"sector": sector, "values": [cells.get((sector, day)) for day in dates]} for sector in order],
    }


def sector_shares(engine: Engine, measure: str, sessions: int = SESSIONS) -> dict:
    column = SHARE_COLUMNS[measure]
    with engine.connect() as conn:
        dates = _session_dates(conn, sessions)
        total = func.sum(func.sum(column)).over(partition_by=MarketDaily.date)
        values = (
            select(
                MarketDaily.sector,
                MarketDaily.date,
                (func.sum(column) * PERCENT / func.nullif(total, 0)).label("value"),
            )
            .where(MarketDaily.date.in_(dates), MarketDaily.sector.is_not(None))
            .group_by(MarketDaily.sector, MarketDaily.date)
        )
        return _grid(conn, dates, values)


def _asset_returns(period: str, since: dt.date):
    by_asset = {"partition_by": MarketDaily.asset, "order_by": MarketDaily.date}
    if period in PERIOD_SESSIONS:
        base = func.lag(MarketDaily.close, PERIOD_SESSIONS[period]).over(**by_asset)
        rows = select(
            MarketDaily.date,
            MarketDaily.sector,
            MarketDaily.market_capitalization,
            (MarketDaily.close / func.nullif(base, 0) - 1).label("change"),
        ).where(MarketDaily.date >= since)
        return rows.subquery()
    unit = PERIOD_UNITS[period]
    previous = select(
        MarketDaily.date,
        MarketDaily.asset,
        MarketDaily.sector,
        MarketDaily.close,
        MarketDaily.market_capitalization,
        func.date_trunc(unit, MarketDaily.date).label("period"),
        func.lag(MarketDaily.close).over(**by_asset).label("previous_close"),
    ).where(MarketDaily.date >= since).subquery()
    base = func.first_value(previous.c.previous_close).over(
        partition_by=(previous.c.asset, previous.c.period),
        order_by=previous.c.date,
    )
    return select(
        previous.c.date,
        previous.c.sector,
        previous.c.market_capitalization,
        (previous.c.close / func.nullif(base, 0) - 1).label("change"),
    ).subquery()


def sector_returns(
        engine: Engine,
        sessions: int = SESSIONS,
        period: str = "1d",
        weighting: str = "equal",
    ) -> dict:
    with engine.connect() as conn:
        dates = _session_dates(conn, sessions)
        if not dates:
            return {"dates": [], "rows": []}
        since = dt.date(dates[0].year, 1, 1) - dt.timedelta(days=LOOKBACK_DAYS)
        changes = _asset_returns(period, since)
        known = changes.c.change.is_not(None)
        if weighting == "market_cap":
            weight = func.sum(changes.c.market_capitalization).filter(known)
            value = func.sum(changes.c.change * changes.c.market_capitalization).filter(known) / func.nullif(weight, 0)
        else:
            value = func.avg(changes.c.change).filter(known)
        values = (
            select(changes.c.sector, changes.c.date, (value * PERCENT).label("value"))
            .where(changes.c.date.in_(dates), changes.c.sector.is_not(None))
            .group_by(changes.c.sector, changes.c.date)
        )
        return _grid(conn, dates, values)
