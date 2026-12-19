from app.extract.statements.schemas import Statement

BALANCE_SHEET_TYPES = ("balance_sheet_assets", "balance_sheet_liabilities")
BALANCE_TOLERANCE = 0.001
MIN_BALANCE_SHEET_LABELS = 4
TOTAL_ROW = "total"
VALUE_FIELDS = ("current_value", "prior_value")


def statement_problems(statement: Statement, statement_type: str) -> list[str]:
    problems = []
    if not statement.items:
        problems.append("returned no items")
    elif any(not item.label.strip() for item in statement.items):
        problems.append("produced item(s) with a blank label")

    current, prior = statement.current_period.strip(), statement.prior_period.strip()
    if not current or not prior:
        problems.append("left a period label blank")
    elif current == prior:
        problems.append(f"gave both periods the same label ({current!r})")

    if statement_type in BALANCE_SHEET_TYPES and statement.items:
        if not any(item.row_type == TOTAL_ROW for item in statement.items):
            problems.append("has line items but no total row")
        distinct_labels = {item.label.strip() for item in statement.items}
        if len(distinct_labels) < MIN_BALANCE_SHEET_LABELS:
            problems.append(f"has only {len(distinct_labels)} distinct line items")

    return problems


def quality(statement: Statement, statement_type: str) -> tuple[int, int]:
    return (-len(statement_problems(statement, statement_type)), len(statement.items))


def grand_total(statement: Statement, value_field: str) -> float | None:
    totals = [item for item in statement.items if item.row_type == TOTAL_ROW]
    if not totals:
        return None
    return getattr(totals[-1], value_field)


def balance_sheet_unbalanced(assets: Statement, liabilities: Statement) -> bool:
    for value_field in VALUE_FIELDS:
        assets_total = grand_total(assets, value_field)
        liabilities_total = grand_total(liabilities, value_field)
        if not assets_total or not liabilities_total:
            continue
        gap = abs(assets_total - liabilities_total)
        if gap / max(abs(assets_total), abs(liabilities_total)) > BALANCE_TOLERANCE:
            return True
    return False
