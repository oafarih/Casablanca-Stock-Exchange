import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Engine

from app.api.deps import get_db_engine
from app.api.schemas import MarketDay, Overview
from app.services import market

router = APIRouter(prefix="/market", tags=["market"])

DbEngine = Annotated[Engine, Depends(get_db_engine)]


@router.get("/overview")
def get_overview(engine: DbEngine) -> Overview:
    result = market.overview(engine)
    if result is None:
        raise HTTPException(status_code=404, detail="No market data yet.")
    return Overview(**result)


@router.get("/daily")
def get_daily(
        engine: DbEngine,
        start: dt.date | None = None,
        end: dt.date | None = None,
    ) -> list[MarketDay]:
    return [MarketDay(**row) for row in market.daily_market(engine, start, end)]
