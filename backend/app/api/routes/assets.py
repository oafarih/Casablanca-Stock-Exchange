import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Engine

from app.api.deps import get_db_engine
from app.api.schemas import (
    AssetDay,
    AssetDetail,
    AssetSummary,
    AssetTrades,
    Correlation,
    PriceBin,
)
from app.services import assets

router = APIRouter(prefix="/assets", tags=["assets"])

DbEngine = Annotated[Engine, Depends(get_db_engine)]
NOT_FOUND = "Unknown asset symbol."
MAX_BINS = 100
MAX_TOP = 50


def _found[T](result: T | None) -> T:
    if result is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return result


@router.get("")
def get_assets(engine: DbEngine) -> list[AssetSummary]:
    return [AssetSummary(**row) for row in assets.list_assets(engine)]


@router.get("/{symbol}")
def get_asset(engine: DbEngine, symbol: str) -> AssetDetail:
    return AssetDetail(**_found(assets.asset_detail(engine, symbol)))


@router.get("/{symbol}/daily")
def get_asset_daily(
        engine: DbEngine,
        symbol: str,
        start: dt.date | None = None,
        end: dt.date | None = None,
    ) -> list[AssetDay]:
    rows = assets.asset_daily(engine, symbol, start, end)
    if not rows and not assets.symbol_exists(engine, symbol):
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return [AssetDay(**row) for row in rows]


@router.get("/{symbol}/trades")
def get_asset_trades(engine: DbEngine, symbol: str, day: dt.date | None = None) -> AssetTrades:
    return AssetTrades(**_found(assets.asset_trades(engine, symbol, day)))


@router.get("/{symbol}/volume-profile")
def get_volume_profile(
        engine: DbEngine,
        symbol: str,
        start: dt.date | None = None,
        end: dt.date | None = None,
        bins: Annotated[int, Query(ge=1, le=MAX_BINS)] = assets.PROFILE_BINS,
    ) -> list[PriceBin]:
    return [PriceBin(**row) for row in _found(assets.volume_profile(engine, symbol, start, end, bins))]


@router.get("/{symbol}/correlations")
def get_correlations(
        engine: DbEngine,
        symbol: str,
        start: dt.date | None = None,
        end: dt.date | None = None,
        top: Annotated[int, Query(ge=1, le=MAX_TOP)] = assets.CORRELATION_TOP,
    ) -> list[Correlation]:
    return [Correlation(**row) for row in _found(assets.asset_correlations(engine, symbol, start, end, top))]
