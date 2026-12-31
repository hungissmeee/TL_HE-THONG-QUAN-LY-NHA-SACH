"""Run the FastAPI backend using settings from the repository-root .env file."""

from __future__ import annotations

from contextlib import closing
import os
import threading
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from uvicorn.config import LOGGING_CONFIG

from backend.book_vote import run_vote_worker
from backend.ghn_tracking import run_tracking_worker
from backend.online_database import connect_online_database, require_vietnam_clock
from backend.online_order_expiry import run_online_order_expiry_worker
from backend.operational_logging import configure_file_log

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", override=False)


def _as_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


def main() -> None:
    workers = max(1, int(os.getenv("BOOKSTORE_API_WORKERS", "1")))
    configure_file_log()

    with closing(connect_online_database()) as connection:
        require_vietnam_clock(connection)

    stop_event = threading.Event()
    expiry_worker = threading.Thread(
        target=run_online_order_expiry_worker,
        args=(stop_event,),
        name="bookhub-online-order-expiry",
        daemon=True,
    )
    tracking_worker = threading.Thread(
        target=run_tracking_worker, args=(stop_event,), name="bookhub-ghn-tracking", daemon=True,
    )
    vote_worker = threading.Thread(
        target=run_vote_worker, args=(stop_event,), name="bookhub-book-vote", daemon=True,
    )
    vote_worker.start()
    expiry_worker.start()
    tracking_worker.start()

    # The API middleware logs route templates. Uvicorn's default access log includes the raw query.
    formatters = {**LOGGING_CONFIG["formatters"], "default": {
        **LOGGING_CONFIG["formatters"]["default"], "()": "backend.operational_logging.SafeFormatter",
    }}
    loggers = {
        **LOGGING_CONFIG["loggers"],
        # Send the sanitized middleware record to the console once. Propagation
        # keeps the rotating file handler on the parent bookstore logger.
        "bookstore.access": {"handlers": ["default"], "level": "INFO", "propagate": True},
        "bookstore.ghn": {"handlers": ["default"], "level": "WARNING", "propagate": True},
    }
    try:
        uvicorn.run(
            "backend.app:app",
            log_config={**LOGGING_CONFIG, "loggers": loggers, "formatters": formatters},
            access_log=False,
            host=os.getenv("BOOKSTORE_API_HOST", "127.0.0.1"),
            port=int(os.getenv("BOOKSTORE_API_PORT", "8000")),
            workers=workers,
            proxy_headers=_as_bool("BOOKSTORE_API_PROXY_HEADERS", False),
            forwarded_allow_ips=os.getenv(
                "BOOKSTORE_API_FORWARDED_ALLOW_IPS", "127.0.0.1"
            ),
        )
    finally:
        stop_event.set()
        expiry_worker.join(timeout=10)
        tracking_worker.join(timeout=10)
        vote_worker.join(timeout=10)


if __name__ == "__main__":
    main()
