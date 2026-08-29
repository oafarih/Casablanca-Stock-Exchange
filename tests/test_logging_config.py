import logging

import pytest

import src.logging_config as logging_config_module
from src.logging_config import setup_logging


def _clear_root_handlers():
    root_logger = logging.getLogger()
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)


@pytest.fixture(autouse=True)
def logging_cleanup(tmp_path, monkeypatch):
    monkeypatch.setattr(logging_config_module, "LOG_DIR", tmp_path / "logs")
    _clear_root_handlers()
    yield
    _clear_root_handlers()


def test_setup_logging_creates_timestamped_log_file_in_script_subfolder(tmp_path):
    _clear_root_handlers()

    setup_logging("test_script")

    log_files = list((tmp_path / "logs" / "test_script").glob("log_*.log"))
    assert len(log_files) == 1


def test_setup_logging_is_idempotent():
    _clear_root_handlers()

    setup_logging("test_script")
    handler_count = len(logging.getLogger().handlers)
    setup_logging("test_script_again")

    assert len(logging.getLogger().handlers) == handler_count


def test_setup_logging_honors_log_level_env_var(monkeypatch):
    _clear_root_handlers()
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    setup_logging("test_script")

    console_handlers = [
        h
        for h in logging.getLogger().handlers
        if isinstance(h, logging.StreamHandler)
        and not isinstance(h, logging.FileHandler)
    ]
    assert len(console_handlers) == 1
    assert console_handlers[0].level == logging.DEBUG


def test_setup_logging_silences_noisy_third_party_loggers():
    _clear_root_handlers()

    setup_logging("test_script")

    assert logging.getLogger("botocore").level == logging.WARNING
    assert logging.getLogger("urllib3").level == logging.WARNING
    assert logging.getLogger("pdfminer").level == logging.WARNING


def test_setup_logging_prunes_oldest_file_at_default_max(tmp_path):
    _clear_root_handlers()
    script_log_dir = tmp_path / "logs" / "test_script"
    script_log_dir.mkdir(parents=True)
    for i in range(10):
        (script_log_dir / f"log_2020-01-{i + 1:02d}_00-00.log").touch()

    setup_logging("test_script")

    remaining = sorted(p.name for p in script_log_dir.glob("log_*.log"))
    assert len(remaining) == 10
    assert "log_2020-01-01_00-00.log" not in remaining
    assert "log_2020-01-02_00-00.log" in remaining


def test_setup_logging_honors_custom_max_files(tmp_path):
    _clear_root_handlers()
    script_log_dir = tmp_path / "logs" / "test_script"
    script_log_dir.mkdir(parents=True)
    for i in range(3):
        (script_log_dir / f"log_2020-01-{i + 1:02d}_00-00.log").touch()

    setup_logging("test_script", max_files=3)

    remaining = sorted(p.name for p in script_log_dir.glob("log_*.log"))
    assert len(remaining) == 3
    assert "log_2020-01-01_00-00.log" not in remaining
