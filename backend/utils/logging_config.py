import logging
import os
import sys
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

import structlog
from dotenv import load_dotenv

load_dotenv()

logs_dir = Path("logs")
logs_dir.mkdir(exist_ok=True)


def _env_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "y", "on"}


DEBUG = _env_bool("DEBUG", False)
LOG_LEVEL = logging.DEBUG if DEBUG else logging.INFO


def setup_logging() -> None:
    root = logging.getLogger()
    if getattr(root, "_logging_configured", False):
        return

    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer(),
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=LOG_LEVEL)

    base_log_path = logs_dir / "product_manager.log"
    file_handler = TimedRotatingFileHandler(
        filename=str(base_log_path),
        when="midnight",
        interval=1,
        backupCount=30,
        utc=False,
        encoding="utf-8",
        delay=True,
    )
    file_handler.setLevel(LOG_LEVEL)

    file_formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    file_handler.setFormatter(file_formatter)

    root.addHandler(file_handler)
    setattr(root, "_logging_configured", True)


def get_logger(name: str) -> structlog.BoundLogger:
    """Return a structured logger instance."""
    return structlog.get_logger(name)
