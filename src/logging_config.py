import logging
import os
from datetime import datetime
from pathlib import Path

from src.constants import ROOT_PATH

LOG_LEVEL_ENV_VAR = "LOG_LEVEL"
LOG_DIR = ROOT_PATH / "logs"
LOG_FILENAME_FORMAT = "log_%Y-%m-%d_%H-%M.log"
LOG_FILENAME_GLOB = "log_*.log"
DEFAULT_MAX_LOG_FILES = 10
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
NOISY_LOGGERS = (
    "boto3",
    "botocore",
    "s3transfer",
    "urllib3",
    "pdfminer",
    "selenium",
    "webdriver_manager",
)


def _prune_old_log_files(script_log_dir: Path, max_files: int) -> None:
    existing = sorted(script_log_dir.glob(LOG_FILENAME_GLOB))
    excess = len(existing) - max_files + 1
    for stale_file in existing[:excess]:
        stale_file.unlink()


def setup_logging(name: str, max_files: int = DEFAULT_MAX_LOG_FILES) -> None:
    root_logger = logging.getLogger()
    if root_logger.handlers:
        return

    root_logger.setLevel(logging.DEBUG)
    formatter = logging.Formatter(LOG_FORMAT)

    level_name = os.environ.get(LOG_LEVEL_ENV_VAR, "INFO").upper()
    console_level = getattr(logging, level_name, logging.INFO)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(console_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    script_log_dir = LOG_DIR / name
    script_log_dir.mkdir(parents=True, exist_ok=True)
    _prune_old_log_files(script_log_dir, max_files)

    log_file = script_log_dir / datetime.now().strftime(LOG_FILENAME_FORMAT)  # noqa: DTZ005
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    for noisy_logger in NOISY_LOGGERS:
        logging.getLogger(noisy_logger).setLevel(logging.WARNING)
