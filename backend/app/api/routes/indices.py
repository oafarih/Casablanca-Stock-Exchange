import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Engine

from app.api.deps import get_db_engine
from app.api.schemas import IndexHistory, IndexPerformance, IndexSummary
from app.services import indices

router = APIRouter(prefix="/indices", tags=["indices"])

DbEngine = Annotated[Engine, Depends(get_db_engine)]
MAX_NAMES = 10


@router.get("")
def get_indices(engine: DbEngine) -> list[IndexSummary]:
    return [IndexSummary(**row) for row in indices.list_indices(engine)]


@router.get("/history")
def get_history(
        engine: DbEngine,
        names: Annotated[list[str], Query(min_length=1, max_length=MAX_NAMES)],
        start: dt.date | None = None,
        end: dt.date | None = None,
    ) -> list[IndexHistory]:
    return [IndexHistory(**row) for row in indices.index_history(engine, names, start, end)]


@router.get("/performance")
def get_performance(
        engine: DbEngine,
        start: dt.date | None = None,
        end: dt.date | None = None,
    ) -> list[IndexPerformance]:
    return [IndexPerformance(**row) for row in indices.performance(engine, start, end)]
