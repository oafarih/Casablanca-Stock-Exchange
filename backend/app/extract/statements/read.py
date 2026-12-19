import time
from dataclasses import dataclass
from pathlib import Path

from ollama import Client

from app.extract.statements import llm
from app.extract.statements.checks import quality, statement_problems
from app.extract.statements.geometry import Box
from app.extract.statements.render import render_crops
from app.extract.statements.schemas import Statement, merge_statements
from app.log import logged

MAX_ATTEMPTS = 3


@dataclass
class Attempt:
    number: int
    raw_outputs: list[str]
    statement: Statement | None
    problems: list[str]
    seconds: float


@dataclass
class StatementRead:
    statement: Statement | None
    attempts: list[Attempt]


def read_attempt(
        number: int, crops: list[bytes], statement_type: str, client: Client | None = None
    ) -> Attempt:
    started = time.perf_counter()
    raw_outputs: list[str] = []
    try:
        for crop in crops:
            raw_outputs.append(llm.ask_model(crop, statement_type, client))
        statement = merge_statements([llm.parse_statement(raw) for raw in raw_outputs])
        problems = statement_problems(statement, statement_type)
    except Exception as exc:
        statement, problems = None, [f"raised {type(exc).__name__}: {exc}"]
    return Attempt(number, raw_outputs, statement, problems, time.perf_counter() - started)


@logged
def read_statement(
        pdf_path: Path, boxes: list[Box], statement_type: str, client: Client | None = None
    ) -> StatementRead:
    crops = render_crops(pdf_path, boxes)
    attempts: list[Attempt] = []
    for number in range(1, MAX_ATTEMPTS + 1):
        attempt = read_attempt(number, crops, statement_type, client)
        attempts.append(attempt)
        if attempt.statement is not None and not attempt.problems:
            break
    candidates = [attempt.statement for attempt in attempts if attempt.statement is not None]
    best = max(candidates, key=lambda statement: quality(statement, statement_type), default=None)
    return StatementRead(best, attempts)
