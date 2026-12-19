from typing import Literal

from pydantic import BaseModel

RowType = Literal["section_header", "data", "total"]


class LineItem(BaseModel):
    label: str
    row_type: RowType
    current_value: float | None = None
    prior_value: float | None = None


class Statement(BaseModel):
    current_period: str
    prior_period: str
    items: list[LineItem]


def merge_statements(statements: list[Statement]) -> Statement:
    current_period = next((s.current_period for s in statements if s.current_period), "")
    prior_period = next((s.prior_period for s in statements if s.prior_period), "")
    items = [item for statement in statements for item in statement.items]
    return Statement(current_period=current_period, prior_period=prior_period, items=items)
