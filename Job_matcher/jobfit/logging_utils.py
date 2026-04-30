from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any


def get_log_file_path(config: dict[str, Any]) -> Path:
    storage_cfg = config.get("storage", {})
    root = Path(storage_cfg.get("resolved_root_dir", "~/.jobfit_strategist")).expanduser()
    return root / "app.log"


def configure_app_logging(config: dict[str, Any]) -> Path:
    log_path = get_log_file_path(config)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("jobfit")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    existing_handler = False
    for handler in logger.handlers:
        if isinstance(handler, RotatingFileHandler) and Path(handler.baseFilename) == log_path:
            existing_handler = True
            break

    if not existing_handler:
        handler = RotatingFileHandler(
            filename=log_path,
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return log_path
