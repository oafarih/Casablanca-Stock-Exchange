from app.extract.statements.checks import (
    balance_sheet_unbalanced,
    grand_total,
    quality,
    statement_problems,
)
from app.extract.statements.schemas import LineItem, Statement


def item(label: str, row_type: str = "data", current: float = 1.0, prior: float = 2.0) -> LineItem:
    return LineItem(label=label, row_type=row_type, current_value=current, prior_value=prior)


def statement(*items: LineItem, current: str = "2025", prior: str = "2024") -> Statement:
    return Statement(current_period=current, prior_period=prior, items=list(items))


def balance_sheet(total_current: float, total_prior: float) -> Statement:
    return statement(
        item("line-1"), item("line-2"), item("line-3"), item("Total", "total", total_current, total_prior)
    )


def test_a_clean_statement_has_no_problems():
    assert statement_problems(balance_sheet(100.0, 90.0), "balance_sheet_assets") == []


def test_no_items_is_a_problem():
    assert statement_problems(statement(), "income_statement") == ["returned no items"]


def test_a_blank_label_is_a_problem():
    problems = statement_problems(statement(item("   ")), "income_statement")
    assert problems == ["produced item(s) with a blank label"]


def test_a_blank_period_is_a_problem():
    problems = statement_problems(statement(item("a"), prior="  "), "income_statement")
    assert problems == ["left a period label blank"]


def test_two_identical_periods_are_a_problem():
    problems = statement_problems(statement(item("a"), current="30 000 000", prior="30 000 000"), "income_statement")
    assert problems == ["gave both periods the same label ('30 000 000')"]


def test_a_balance_sheet_needs_a_total_row():
    problems = statement_problems(statement(item("a"), item("b"), item("c"), item("d")), "balance_sheet_liabilities")
    assert problems == ["has line items but no total row"]


def test_a_balance_sheet_needs_four_distinct_labels():
    problems = statement_problems(statement(item("a"), item("b"), item("Total", "total")), "balance_sheet_assets")
    assert problems == ["has only 3 distinct line items"]


def test_other_statements_need_no_total_row_or_four_labels():
    assert statement_problems(statement(item("a")), "cash_flow_statement") == []


def test_quality_prefers_fewer_problems_then_more_items():
    rich_but_blank_period = statement(*[item(f"line-{i}") for i in range(10)], prior="")
    clean = statement(item("a"))
    longer_clean = statement(item("a"), item("b"))
    assert quality(clean, "income_statement") > quality(rich_but_blank_period, "income_statement")
    assert quality(longer_clean, "income_statement") > quality(clean, "income_statement")


def test_grand_total_is_the_last_total_row():
    sheet = statement(item("TOTAL I", "total", 10.0, 9.0), item("a"), item("TOTAL GENERAL", "total", 30.0, 27.0))
    assert grand_total(sheet, "current_value") == 30.0
    assert grand_total(sheet, "prior_value") == 27.0


def test_grand_total_is_none_without_a_total_row():
    assert grand_total(statement(item("a")), "current_value") is None


def test_balance_check_flags_a_misread_but_not_rounding():
    assets = balance_sheet(1_000_000.0, 900_000.0)
    assert balance_sheet_unbalanced(assets, balance_sheet(1_010_000.0, 900_000.0))
    assert not balance_sheet_unbalanced(assets, balance_sheet(1_000_001.0, 899_999.0))


def test_balance_check_skips_a_period_without_totals():
    assets = balance_sheet(1_000_000.0, 900_000.0)
    no_totals = statement(item("a"), item("b"))
    assert not balance_sheet_unbalanced(assets, no_totals)
