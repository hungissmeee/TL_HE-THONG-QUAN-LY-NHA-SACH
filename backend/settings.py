"""Cấu hình backend web; không chứa thông tin bí mật mặc định."""
from dataclasses import dataclass
import os


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    session_cookie_name: str
    csrf_cookie_name: str
    session_idle_seconds: int
    session_absolute_seconds: int
    cookie_secure: bool
    allowed_origins: tuple[str, ...]

    @classmethod
    def from_env(cls) -> "Settings":
        origins = tuple(
            item.strip()
            for item in os.getenv(
                "BOOKSTORE_WEB_ALLOWED_ORIGINS", "http://localhost:80,http://127.0.0.1:80,http://localhost:12345,http://127.0.0.1:12345"
            ).split(",")
            if item.strip()
        )
        return cls(
            session_cookie_name=os.getenv("BOOKSTORE_SESSION_COOKIE", "bookstore_session"),
            csrf_cookie_name=os.getenv("BOOKSTORE_CSRF_COOKIE", "bookstore_csrf"),
            session_idle_seconds=max(60, int(os.getenv("BOOKSTORE_SESSION_IDLE_SECONDS", "604800"))),
            session_absolute_seconds=max(300, int(os.getenv("BOOKSTORE_SESSION_ABSOLUTE_SECONDS", "604800"))),
            cookie_secure=_as_bool(os.getenv("BOOKSTORE_COOKIE_SECURE"), False),
            allowed_origins=origins,
        )
