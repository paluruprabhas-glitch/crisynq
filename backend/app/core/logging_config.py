import logging
import sys


def configure_logging(level: str = "INFO") -> None:
    """Configure consistent structured application logging across all CRISYNQ modules."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        stream=sys.stdout,
        force=True,
    )
