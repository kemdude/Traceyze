from __future__ import annotations

import logging
from pathlib import Path


LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
CONSOLE_HANDLER_NAME = "network_forensics_console"
CONSOLE_LOGGING_ENABLED = True


def setup_logging(console_enabled: bool | None = None) -> None:
    global CONSOLE_LOGGING_ENABLED

    if console_enabled is not None:
        CONSOLE_LOGGING_ENABLED = console_enabled

    root_logger = logging.getLogger("network_forensics")
    root_logger.setLevel(logging.INFO)
    root_logger.propagate = False

    if CONSOLE_LOGGING_ENABLED:
        _ensure_console_handler(root_logger)
    else:
        set_console_logging(False)


def set_console_logging(enabled: bool) -> None:
    global CONSOLE_LOGGING_ENABLED

    CONSOLE_LOGGING_ENABLED = enabled
    root_logger = logging.getLogger("network_forensics")
    root_logger.setLevel(logging.INFO)
    root_logger.propagate = False

    if enabled:
        _ensure_console_handler(root_logger)
        return

    for handler in list(root_logger.handlers):
        if getattr(handler, "name", "") == CONSOLE_HANDLER_NAME:
            root_logger.removeHandler(handler)
            handler.close()


def get_case_logger(case_dir: Path, case_id: str) -> logging.Logger:
    setup_logging()
    logger = logging.getLogger(f"network_forensics.case.{case_id}")
    logger.setLevel(logging.INFO)
    logger.propagate = True

    case_dir.mkdir(parents=True, exist_ok=True)
    log_path = case_dir / "analysis.log"

    if not any(
        isinstance(handler, logging.FileHandler) and Path(handler.baseFilename) == log_path
        for handler in logger.handlers
    ):
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter(LOG_FORMAT))
        logger.addHandler(file_handler)

    return logger


def _ensure_console_handler(root_logger: logging.Logger) -> None:
    if any(getattr(handler, "name", "") == CONSOLE_HANDLER_NAME for handler in root_logger.handlers):
        return

    console_handler = logging.StreamHandler()
    console_handler.set_name(CONSOLE_HANDLER_NAME)
    console_handler.setFormatter(logging.Formatter(LOG_FORMAT))
    root_logger.addHandler(console_handler)
