import json
from types import SimpleNamespace

import pytest

from app.extract.statements.llm import (
    DEFAULT_MODEL,
    KEEP_ALIVE,
    MODEL_ENV_VAR,
    OPTIONS,
    ask_model,
    model_name,
    parse_statement,
)
from app.extract.statements.schemas import Statement

STATEMENT_DICT = {
    "current_period": "31/12/2025",
    "prior_period": "31/12/2024",
    "items": [
        {
            "label": "Chiffre d'affaires",
            "row_type": "data",
            "current_value": 1304909.75,
            "prior_value": 1243449.54,
        },
    ],
}


class FakeClient:
    def __init__(self, content: str | None):
        self.content = content
        self.calls: list[dict] = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(message=SimpleNamespace(content=self.content))


def test_ask_model_sends_the_crop_the_prompt_and_the_schema(monkeypatch):
    monkeypatch.delenv(MODEL_ENV_VAR, raising=False)
    client = FakeClient(json.dumps(STATEMENT_DICT))

    raw = ask_model(b"png bytes", "balance_sheet_assets", client)

    [call] = client.calls
    [message] = call["messages"]
    assert raw == json.dumps(STATEMENT_DICT)
    assert call["model"] == DEFAULT_MODEL
    assert message["images"] == [b"png bytes"]
    assert "bilan actif" in message["content"]
    assert call["format"] == Statement.model_json_schema()
    assert call["options"] == OPTIONS
    assert call["keep_alive"] == KEEP_ALIVE


def test_ask_model_returns_an_empty_answer_as_an_empty_string():
    assert ask_model(b"png bytes", "income_statement", FakeClient(None)) == ""


def test_model_name_reads_ollama_model(monkeypatch):
    monkeypatch.setenv(MODEL_ENV_VAR, "qwen3-vl:8b")
    assert model_name() == "qwen3-vl:8b"


def test_parse_statement_reads_valid_json():
    statement = parse_statement(json.dumps(STATEMENT_DICT))
    assert statement.current_period == "31/12/2025"
    assert statement.items[0].current_value == 1304909.75


def test_parse_statement_ignores_a_unit_the_model_still_reports():
    statement = parse_statement(json.dumps({**STATEMENT_DICT, "unit": "EN KMAD"}))
    assert not hasattr(statement, "unit")


def test_parse_statement_repairs_a_missing_comma():
    malformed = (
        '{"current_period": "2025", "prior_period": "2024", "items": '
        '[{"label": "Chiffre d\'affaires" "row_type": "data", '
        '"current_value": 100.0, "prior_value": 90.0}]}'
    )
    statement = parse_statement(malformed)
    assert statement.items[0].label == "Chiffre d'affaires"
    assert statement.items[0].current_value == 100.0


def test_parse_statement_keeps_what_came_before_a_cut_off_answer():
    truncated = (
        '{"current_period": "2025", "prior_period": "2024", "items": '
        '[{"label": "Chiffre d\'affaires", "row_type": "data", "current_value": 100.0, "prior_val'
    )
    statement = parse_statement(truncated)
    assert statement.items[0].label == "Chiffre d'affaires"
    assert statement.items[0].current_value == 100.0


def test_parse_statement_rejects_an_answer_that_is_not_an_object():
    with pytest.raises(ValueError):
        parse_statement("[1, 2]")
