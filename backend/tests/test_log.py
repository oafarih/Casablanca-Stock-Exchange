import pytest
from loguru import logger

from app.log import logged


@pytest.fixture
def messages():
    captured: list[str] = []
    sink_id = logger.add(captured.append, level="DEBUG", format="{level} {message}")
    yield captured
    logger.remove(sink_id)


def test_logged_returns_result_and_logs_start_and_done(messages):
    @logged
    def add(a, b):
        return a + b

    assert add(2, 3) == 5
    assert messages[0].startswith("INFO start ")
    assert "add(2, 3)" in messages[0]
    assert messages[1].startswith("INFO done ")
    assert messages[1].rstrip().endswith("-> 5")


def test_logged_uses_given_level(messages):
    @logged(level="DEBUG")
    def noop():
        return None

    noop()
    assert all(m.startswith("DEBUG ") for m in messages)


def test_logged_reraises_and_logs_failure(messages):
    @logged
    def boom():
        raise ValueError("bad")

    with pytest.raises(ValueError):
        boom()
    assert any(m.startswith("ERROR failed ") for m in messages)


def test_logged_suppress_returns_none(messages):
    @logged(suppress=True)
    def boom():
        raise ValueError("bad")

    assert boom() is None
    assert any(m.startswith("ERROR failed ") for m in messages)


def test_logged_summarizes_collections_and_objects(messages):
    @logged
    def make(items):
        return {"a": 1, "b": 2}

    make([1, 2, 3])
    assert "make(list[3])" in messages[0]
    assert messages[1].rstrip().endswith("-> dict[2]")


def test_logged_shows_class_arguments_by_name(messages):
    class Prices:
        pass

    @logged
    def count(model):
        return 3

    count(Prices)
    assert "count(Prices)" in messages[0]
