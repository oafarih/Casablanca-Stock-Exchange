import pytest
from pydantic import ValidationError

from app.extract.statements.schemas import LineItem, Statement, merge_statements


def statement(*labels: str, current: str = "2025", prior: str = "2024") -> Statement:
    items = [LineItem(label=label, row_type="data", current_value=1.0, prior_value=2.0) for label in labels]
    return Statement(current_period=current, prior_period=prior, items=items)


def test_line_item_accepts_null_values():
    item = LineItem(label="Chiffre d'affaires", row_type="data", current_value=1304909.75, prior_value=None)
    assert item.current_value == 1304909.75
    assert item.prior_value is None


def test_line_item_values_default_to_none():
    item = LineItem(label="x", row_type="data")
    assert (item.current_value, item.prior_value) == (None, None)


def test_line_item_rejects_an_unknown_row_type():
    with pytest.raises(ValidationError):
        LineItem(label="x", row_type="subtotal")


def test_statement_requires_both_periods_and_has_no_unit():
    assert "unit" not in Statement.model_fields
    with pytest.raises(ValidationError):
        Statement(items=[])


def test_statement_round_trips_through_a_dict():
    original = statement("Chiffre d'affaires", "TOTAL")
    assert Statement.model_validate(original.model_dump()) == original


def test_merge_statements_concatenates_items_in_box_order():
    merged = merge_statements([statement("a"), statement("b")])
    assert [item.label for item in merged.items] == ["a", "b"]


def test_merge_statements_takes_the_first_non_empty_periods():
    merged = merge_statements([statement(current="", prior=""), statement(current="31/12/2025", prior="31/12/2024")])
    assert (merged.current_period, merged.prior_period) == ("31/12/2025", "31/12/2024")


def test_merge_statements_leaves_periods_empty_when_no_box_has_them():
    merged = merge_statements([statement(current="", prior="")])
    assert (merged.current_period, merged.prior_period) == ("", "")
