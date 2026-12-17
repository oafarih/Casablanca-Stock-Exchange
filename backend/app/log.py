import functools
import os
import sys
import time
from datetime import date
from pathlib import Path

from loguru import logger

from app.constants import ROOT_PATH

LOG_DIR = ROOT_PATH / "logs"
LOG_LEVEL_ENV_VAR = "LOG_LEVEL"
MAX_LOG_FILES = 10
SIMPLE_TYPES = (str, int, float, bool, date, Path)

logger.remove()
logger.add(sys.stderr, level=os.environ.get(LOG_LEVEL_ENV_VAR, "INFO").upper())
logger.add(
    LOG_DIR / Path(sys.argv[0]).stem / "log_{time:YYYY-MM-DD_HH-mm}.log",
    level="DEBUG",
    retention=MAX_LOG_FILES,
    encoding="utf-8",
    delay=True,
)


def _describe(value) -> str:
    if isinstance(value, type):
        return value.__name__
    if value is None or isinstance(value, SIMPLE_TYPES):
        text = repr(value)
        return text if len(text) <= 80 else text[:77] + "..."
    if hasattr(value, "__len__"):
        return f"{type(value).__name__}[{len(value)}]"
    return type(value).__name__


def _describe_call(args: tuple, kwargs: dict) -> str:
    parts = [_describe(a) for a in args]
    parts += [f"{k}={_describe(v)}" for k, v in kwargs.items()]
    return ", ".join(parts)


def logged(func=None, *, level: str = "INFO", suppress: bool = False):
    def decorate(f):
        name = f.__qualname__
        origin = {"name": f.__module__, "function": f.__name__, "line": f.__code__.co_firstlineno}
        log = logger.patch(lambda record: record.update(origin))

        @functools.wraps(f)
        def wrapper(*args, **kwargs):
            call = _describe_call(args, kwargs)
            log.log(level, "start {}({})", name, call)
            started = time.perf_counter()
            try:
                result = f(*args, **kwargs)
            except Exception:
                log.opt(exception=True).error("failed {}({})", name, call)
                if suppress:
                    return None
                raise
            elapsed = time.perf_counter() - started
            log.log(
                level, "done {}({}) in {:.2f}s -> {}", name, call, elapsed, _describe(result)
            )
            return result

        return wrapper

    return decorate if func is None else decorate(func)
