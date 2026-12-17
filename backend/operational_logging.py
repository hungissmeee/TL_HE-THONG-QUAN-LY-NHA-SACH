"""Keep raw URLs, headers, transport traces and database errors out of operational logs."""
from copy import copy
import logging
from logging.handlers import TimedRotatingFileHandler
import os
from pathlib import Path
from traceback import extract_tb

from uvicorn.logging import DefaultFormatter


class SafeFormatter(DefaultFormatter):
    def format(self, record):
        if record.exc_info:
            record = copy(record)
            # A different handler may have already cached the full exception.
            record.exc_text = None
            record.args = ()
            record.msg = str(record.msg).split("%", 1)[0].rstrip()
        return super().format(record)

    def formatException(self, exc_info):
        frames = extract_tb(exc_info[2])
        origin = f" at {frames[-1].name}:{frames[-1].lineno}" if frames else ""
        return exc_info[0].__name__ + origin


def configure_file_log():
    directory = os.getenv("BOOKSTORE_LOG_DIR", "logs").strip()
    if not directory:
        return
    path = Path(directory).resolve() / f"bookhub-api-{os.getpid()}.log"
    # Never attach this handler to the root logger. HTTP libraries log full query strings.
    logger = logging.getLogger("bookstore")
    if any(getattr(handler, "baseFilename", None) == str(path) for handler in logger.handlers):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = TimedRotatingFileHandler(str(path), when="midnight", backupCount=14,
                                       encoding="utf-8", delay=True)
    handler.setFormatter(SafeFormatter("%(asctime)s %(levelname)s %(name)s %(message)s", use_colors=False))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
