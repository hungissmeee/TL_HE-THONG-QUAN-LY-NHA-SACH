"""Run the FastAPI backend using settings from the repository-root .env file."""

from __future__ import annotations

import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", override=False)


def _as_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


def main() -> None:
    workers = int(os.getenv("BOOKSTORE_API_WORKERS", "1"))
    if workers != 1:
        raise SystemExit(
            "BOOKSTORE_API_WORKERS phải bằng 1 vì session hiện lưu trong RAM."
        )

    uvicorn.run(
        "backend.app:app",
        host=os.getenv("BOOKSTORE_API_HOST", "127.0.0.1"),
        port=int(os.getenv("BOOKSTORE_API_PORT", "8000")),
        workers=1,
        proxy_headers=_as_bool("BOOKSTORE_API_PROXY_HEADERS", False),
        forwarded_allow_ips=os.getenv(
            "BOOKSTORE_API_FORWARDED_ALLOW_IPS", "127.0.0.1"
        ),
    )


if __name__ == "__main__":
    main()
