"""Structured logging configuration compatible with local stdout and AWS CloudWatch."""

import logging
import sys


def configure_logging() -> logging.Logger:
    """Configure application logger with clean structured formatting."""
    logger = logging.getLogger("frostlink")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger


logger = configure_logging()
