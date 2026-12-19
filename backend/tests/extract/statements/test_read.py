import json
from types import SimpleNamespace

from app.extract.statements.geometry import Box
from app.extract.statements.read import MAX_ATTEMPTS, read_statement

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
FIRST_BOX = Box(1, 65, 88, 543, 611)
SECOND_BOX = Box(2, 65, 88, 543, 611)


def answer(*labels: str, prior: str = "2024") -> str:
    items = [{"label": label, "row_type": "data", "current_value": 1.0, "prior_value": 2.0} for label in labels]
    return json.dumps({"current_period": "2025", "prior_period": prior, "items": items})


class ScriptedClient:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.images: list[bytes] = []

    def chat(self, **kwargs):
        self.images.extend(kwargs["messages"][0]["images"])
        next_answer = self.answers.pop(0)
        if isinstance(next_answer, Exception):
            raise next_answer
        return SimpleNamespace(message=SimpleNamespace(content=next_answer))


def test_a_clean_first_read_is_kept_after_one_attempt(statement_pdf):
    client = ScriptedClient(answer("Chiffre d'affaires"))

    result = read_statement(statement_pdf, [FIRST_BOX], "income_statement", client)

    assert len(result.attempts) == 1
    assert result.statement.items[0].label == "Chiffre d'affaires"
    assert result.attempts[0].raw_outputs == [answer("Chiffre d'affaires")]
    assert client.images[0].startswith(PNG_MAGIC)


def test_each_box_gets_its_own_call_and_the_rows_follow_box_order(statement_pdf):
    client = ScriptedClient(answer("from box 1"), answer("from box 2"))

    result = read_statement(statement_pdf, [FIRST_BOX, SECOND_BOX], "income_statement", client)

    assert len(client.images) == 2
    assert client.images[0] != client.images[1]
    assert [item.label for item in result.statement.items] == ["from box 1", "from box 2"]


def test_an_empty_read_is_retried(statement_pdf):
    client = ScriptedClient(answer(), answer("second try"))

    result = read_statement(statement_pdf, [FIRST_BOX], "income_statement", client)

    assert len(result.attempts) == 2
    assert result.attempts[0].problems == ["returned no items"]
    assert result.statement.items[0].label == "second try"


def test_a_failed_call_is_retried(statement_pdf):
    client = ScriptedClient(ConnectionError("ollama is down"), answer("second try"))

    result = read_statement(statement_pdf, [FIRST_BOX], "income_statement", client)

    assert result.attempts[0].statement is None
    assert result.attempts[0].problems == ["raised ConnectionError: ollama is down"]
    assert result.statement.items[0].label == "second try"


def test_the_best_attempt_is_kept_not_the_last(statement_pdf):
    rich = answer(*[f"line-{i}" for i in range(10)], prior="")
    client = ScriptedClient(rich, answer(), answer())

    result = read_statement(statement_pdf, [FIRST_BOX], "income_statement", client)

    assert len(result.attempts) == MAX_ATTEMPTS
    assert len(result.statement.items) == 10


def test_no_statement_when_every_attempt_fails(statement_pdf):
    client = ScriptedClient("not json", RuntimeError("boom"), RuntimeError("boom"))

    result = read_statement(statement_pdf, [FIRST_BOX], "income_statement", client)

    assert result.statement is None
    assert len(result.attempts) == MAX_ATTEMPTS
    assert result.attempts[0].raw_outputs == ["not json"]
    assert result.attempts[0].problems[0].startswith("raised ValidationError")


def test_reading_writes_no_image_file(statement_pdf, tmp_path):
    read_statement(statement_pdf, [FIRST_BOX, SECOND_BOX], "income_statement", ScriptedClient(answer("a"), answer("b")))
    assert list(tmp_path.iterdir()) == [statement_pdf]
