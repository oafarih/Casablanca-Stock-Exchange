import os
from functools import lru_cache

import json_repair
from ollama import Client
from pydantic import ValidationError

from app.extract.statements.prompts import build_prompt
from app.extract.statements.schemas import Statement
from app.log import logged

MODEL_ENV_VAR = "OLLAMA_MODEL"
DEFAULT_MODEL = "qwen3-vl:8b-instruct-q8_0"
USER_ROLE = "user"
OPTIONS = {"num_ctx": 24576, "temperature": 0.1, "num_predict": 16384}
KEEP_ALIVE = "30m"


def model_name() -> str:
    return os.environ.get(MODEL_ENV_VAR, DEFAULT_MODEL)


@lru_cache
def get_client() -> Client:
    return Client()


@logged(level="DEBUG")
def ask_model(image: bytes, statement_type: str, client: Client | None = None) -> str:
    response = (client or get_client()).chat(
        model=model_name(),
        messages=[{"role": USER_ROLE, "content": build_prompt(statement_type), "images": [image]}],
        format=Statement.model_json_schema(),
        options=OPTIONS,
        keep_alive=KEEP_ALIVE,
    )
    return response.message.content or ""


def parse_statement(raw: str) -> Statement:
    try:
        return Statement.model_validate_json(raw)
    except ValidationError:
        return Statement.model_validate(json_repair.loads(raw))
