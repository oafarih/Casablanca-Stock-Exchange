import pytest

from app.constants import STATEMENT_TYPES
from app.extract.statements.prompts import STATEMENT_LABELS, build_prompt


def test_statement_labels_cover_every_statement_type():
    assert set(STATEMENT_LABELS) == set(STATEMENT_TYPES)


def test_build_prompt_rejects_an_unknown_statement_type():
    with pytest.raises(KeyError):
        build_prompt("not_a_statement")


def test_build_prompt_names_the_statement():
    prompt = build_prompt("income_statement")
    assert STATEMENT_LABELS["income_statement"] in prompt
    assert "{label}" not in prompt


def test_build_prompt_does_not_ask_for_the_unit():
    prompt = build_prompt("balance_sheet_assets")
    assert "`unit`" not in prompt
    assert "rescaling" in prompt


def test_build_prompt_rules_out_the_unit_designator_as_a_period():
    prompt = build_prompt("income_statement")
    assert "EN MAD" in prompt
    assert "never a period" in prompt


def test_build_prompt_describes_an_image_input():
    assert "image" in build_prompt("income_statement").lower()


def test_build_prompt_keeps_two_periods_only():
    prompt = build_prompt("income_statement")
    assert "current_period" in prompt
    assert "prior_period" in prompt
    assert "third" in prompt.lower()


def test_build_prompt_excludes_columns_that_are_not_periods():
    prompt = build_prompt("cash_flow_statement")
    for column in ("Notes", "Variation", "Brut", "Amortissements", "ACTIF"):
        assert column in prompt


def test_build_prompt_forbids_merging_blank_rows_into_the_next_label():
    prompt = build_prompt("balance_sheet_assets").lower()
    assert "never" in prompt
    assert "merge" in prompt
    assert "blank" in prompt


def test_build_prompt_strips_stray_characters_from_periods():
    assert "footnote" in build_prompt("income_statement").lower()


def test_build_prompt_keeps_the_worked_examples():
    prompt = build_prompt("balance_sheet_assets")
    assert "48 398 372,63" in prompt
    assert "683.176.667" in prompt
    assert "31058297.96" in prompt
