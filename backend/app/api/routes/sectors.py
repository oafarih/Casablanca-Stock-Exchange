from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Engine

from app.api.deps import get_db_engine
from app.api.schemas import SectorGrid
from app.services import sectors

router = APIRouter(prefix="/sectors", tags=["sectors"])

DbEngine = Annotated[Engine, Depends(get_db_engine)]
MAX_SESSIONS = 250
Sessions = Annotated[int, Query(ge=1, le=MAX_SESSIONS)]


@router.get("/market-cap")
def get_market_cap_shares(engine: DbEngine, sessions: Sessions = sectors.SESSIONS) -> SectorGrid:
    return SectorGrid(**sectors.sector_shares(engine, "market_cap", sessions))


@router.get("/traded-value")
def get_traded_value_shares(engine: DbEngine, sessions: Sessions = sectors.SESSIONS) -> SectorGrid:
    return SectorGrid(**sectors.sector_shares(engine, "traded_value", sessions))


@router.get("/returns")
def get_sector_returns(
        engine: DbEngine,
        sessions: Sessions = sectors.SESSIONS,
        period: Literal["1d", "5d", "mtd", "ytd"] = "1d",
        weighting: Literal["equal", "market_cap"] = "equal",
    ) -> SectorGrid:
    return SectorGrid(**sectors.sector_returns(engine, sessions, period, weighting))
