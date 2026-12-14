"""Phiên đăng nhập và giới hạn đăng nhập sai trong bộ nhớ backend.

Store này phù hợp với một tiến trình FastAPI duy nhất. Mật khẩu SQL cần để mở
lại kết nối theo từng request chỉ tồn tại trong RAM và không được gửi đến client.
"""
from __future__ import annotations

import hashlib
import secrets
import threading
import time
from typing import Any


class SessionStore:
    """Thread-safe in-memory session and login rate-limit store."""

    def __init__(self, settings: Any):
        self.settings = settings
        self._sessions: dict[str, dict[str, Any]] = {}
        self._login_failures: dict[str, tuple[int, float]] = {}
        self._lock = threading.RLock()

    def _prune_expired_locked(self, now: float) -> None:
        idle_limit = self.settings.session_idle_seconds
        expired = [
            sid for sid, record in self._sessions.items()
            if now >= record["expires_at"] or now - record["last_seen_at"] >= idle_limit
        ]
        for sid in expired:
            self._sessions.pop(sid, None)
        expired_failures = [
            key for key, (_, deadline) in self._login_failures.items()
            if now >= deadline
        ]
        for key in expired_failures:
            self._login_failures.pop(key, None)

    def create(self, username: str, password: str, principal: dict[str, Any]):
        now = time.time()
        session_id = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(32)
        record = {
            "username": username,
            "sql_password": password,
            "principal": principal,
            "csrf_token": csrf_token,
            "created_at": int(now),
            "last_seen_at": now,
            "expires_at": now + self.settings.session_absolute_seconds,
        }
        with self._lock:
            self._prune_expired_locked(now)
            self._sessions[session_id] = record
        return session_id, csrf_token, dict(record)

    def load(self, session_id: str) -> dict[str, Any] | None:
        now = time.time()
        with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                return None
            if (
                now >= record["expires_at"]
                or now - record["last_seen_at"] >= self.settings.session_idle_seconds
            ):
                self._sessions.pop(session_id, None)
                return None
            record["last_seen_at"] = now
            return dict(record)

    def update_principal(self, session_id: str, record: dict[str, Any], principal: dict[str, Any]) -> None:
        with self._lock:
            stored = self._sessions.get(session_id)
            if stored is not None:
                stored["principal"] = principal
                record["principal"] = principal

    def rotate_sql_password(self, session_id: str, record: dict[str, Any], new_password: str, principal: dict[str, Any]) -> None:
        with self._lock:
            stored = self._sessions.get(session_id)
            if stored is None:
                raise RuntimeError("Phiên đăng nhập đã hết hạn.")
            stored["sql_password"] = new_password
            stored["principal"] = principal
            record["sql_password"] = new_password
            record["principal"] = principal

    def revoke(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    @staticmethod
    def _failure_key(username: str, client_ip: str) -> str:
        return hashlib.sha256(
            f"{username.casefold()}|{client_ip}".encode("utf-8")
        ).hexdigest()

    def is_login_rate_limited(self, username: str, client_ip: str, limit: int = 5) -> bool:
        key = self._failure_key(username, client_ip)
        now = time.time()
        with self._lock:
            current = self._login_failures.get(key)
            if current is None:
                return False
            count, expires_at = current
            if now >= expires_at:
                self._login_failures.pop(key, None)
                return False
            return count >= limit

    def register_login_failure(self, username: str, client_ip: str) -> None:
        key = self._failure_key(username, client_ip)
        now = time.time()
        with self._lock:
            current = self._login_failures.get(key)
            if current is None or now >= current[1]:
                self._login_failures[key] = (1, now + 60)
            else:
                self._login_failures[key] = (current[0] + 1, current[1])

    def clear_login_failures(self, username: str, client_ip: str) -> None:
        key = self._failure_key(username, client_ip)
        with self._lock:
            self._login_failures.pop(key, None)
