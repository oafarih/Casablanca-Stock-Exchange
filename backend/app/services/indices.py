import datetime as dt

from sqlalchemy import Engine, func, select
from sqlalchemy.dialects.postgresql import distinct_on

from app.constants import BROAD_INDEXES, INDEXES
from app.db.models import BulletinIndex

PERCENT = 100
MONTH_DAYS = 30
YEAR_DAYS = 365
BROAD = "broad"
SECTOR = "sector"


def _group(name: str) -> str:
    return BROAD if name in BROAD_INDEXES else SECTOR


def _order(name: str) -> tuple[int, str]:
    return (INDEXES.index(name), name) if name in INDEXES else (len(INDEXES), name)


def _return(close: float | None, reference: float | None) -> float | None:
    if close is None or not reference:
        return None
    return (close / reference - 1) * PERCENT


def _daily_closes():
    return (
        select(
            BulletinIndex.asset,
            BulletinIndex.date,
            func.max(BulletinIndex.close).label("close"),
        )
        .where(BulletinIndex.close.is_not(None))
        .group_by(BulletinIndex.asset, BulletinIndex.date)
        .subquery()
    )


def _closes_on_or_before(conn, day: dt.date) -> dict[str, float]:
    closes = _daily_closes()
    query = (
        select(closes.c.asset, closes.c.close)
        .where(closes.c.date <= day)
        .ext(distinct_on(closes.c.asset))
        .order_by(closes.c.asset, closes.c.date.desc())
    )
    return dict(conn.execute(query).all())


def list_indices(engine: Engine) -> list[dict]:
    closes = _daily_closes()
    rank = func.row_number().over(partition_by=closes.c.asset, order_by=closes.c.date.desc())
    ranked = select(closes, rank.label("rank")).subquery()
    query = select(ranked.c.asset, ranked.c.date, ranked.c.close, ranked.c.rank).where(ranked.c.rank <= 2)
    with engine.connect() as conn:
        latest: dict[str, dict] = {}
        previous: dict[str, float] = {}
        for row in conn.execute(query):
            if row.rank == 1:
                latest[row.asset] = {"date": row.date, "close": row.close}
            else:
                previous[row.asset] = row.close
        if not latest:
            return []
        last_day = max(row["date"] for row in latest.values())
        month = _closes_on_or_before(conn, last_day - dt.timedelta(days=MONTH_DAYS))
        ytd = _closes_on_or_before(conn, dt.date(last_day.year - 1, 12, 31))
        year = _closes_on_or_before(conn, last_day - dt.timedelta(days=YEAR_DAYS))
    return [
        {
            "name": name,
            "group": _group(name),
            "date": row["date"],
            "close": row["close"],
            "day_change": _return(row["close"], previous.get(name)),
            "month_return": _return(row["close"], month.get(name)),
            "ytd_return": _return(row["close"], ytd.get(name)),
            "year_return": _return(row["close"], year.get(name)),
        }
        for name, row in sorted(latest.items(), key=lambda item: _order(item[0]))
    ]


def index_history(
        engine: Engine,
        names: list[str],
        start: dt.date | None = None,
        end: dt.date | None = None,
    ) -> list[dict]:
    closes = _daily_closes()
    query = (
        select(closes.c.asset, closes.c.date, closes.c.close)
        .where(closes.c.asset.in_(names))
        .order_by(closes.c.asset, closes.c.date)
    )
    if start is not None:
        query = query.where(closes.c.date >= start)
    if end is not None:
        query = query.where(closes.c.date <= end)
    points: dict[str, list[dict]] = {}
    with engine.connect() as conn:
        for row in conn.execute(query):
            points.setdefault(row.asset, []).append({"date": row.date, "close": row.close})
    return [{"name": name, "points": points[name]} for name in names if name in points]


def performance(
        engine: Engine,
        start: dt.date | None = None,
        end: dt.date | None = None,
    ) -> list[dict]:
    closes = _daily_closes()

    def edge(conn, *conditions, newest: bool) -> dict:
        order = closes.c.date.desc() if newest else closes.c.date
        query = (
            select(closes.c.asset, closes.c.date, closes.c.close)
            .where(*conditions)
            .ext(distinct_on(closes.c.asset))
            .order_by(closes.c.asset, order)
        )
        return {row.asset: row for row in conn.execute(query)}

    in_range = [
        *([] if start is None else [closes.c.date >= start]),
        *([] if end is None else [closes.c.date <= end]),
    ]
    with engine.connect() as conn:
        last = edge(conn, *in_range, newest=True)
        base = edge(conn, *in_range, newest=False)
        if start is not None:
            base |= edge(conn, closes.c.date <= start, newest=True)
    return [
        {
            "name": name,
            "group": _group(name),
            "start_date": base[name].date,
            "end_date": last[name].date,
            "pct_change": _return(last[name].close, base[name].close),
        }
        for name in sorted(last, key=_order)
    ]
