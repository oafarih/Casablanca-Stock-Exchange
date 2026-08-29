import logging

import src.logging_config as logging_config_module
from src.logging_config import setup_logging


def _clear_root_handlers():
    root_logger = logging.getLogger()
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)


def test_setup_logging_creates_log_file(tmp_path, monkeypatch):
    monkeypatch.setattr(logging_config_module, "LOG_DIR", tmp_path / "logs")
    _clear_root_handlers()

    setup_logging("test_script")

    assert (tmp_path / "logs" / "test_script.log").exists()
    _clear_root_handlers()


def test_setup_logging_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(logging_config_module, "LOG_DIR", tmp_path / "logs")
    _clear_root_handlers()

    setup_logging("test_script")
    handler_count = len(logging.getLogger().handlers)
    setup_logging("test_script_again")

    assert len(logging.getLogger().handlers) == handler_count
    _clear_root_handlers()


def test_setup_logging_honors_log_level_env_var(tmp_path, monkeypatch):
    monkeypatch.setattr(logging_config_module, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    _clear_root_handlers()

    setup_logging("test_script")

    console_handlers = [
        h
        for h in logging.getLogger().handlers
        if isinstance(h, logging.StreamHandler)
        and not isinstance(h, logging.FileHandler)
    ]
    assert len(console_handlers) == 1
    assert console_handlers[0].level == logging.DEBUG
    _clear_root_handlers()
