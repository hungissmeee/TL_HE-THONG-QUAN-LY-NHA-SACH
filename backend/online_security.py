"""Phiên storefront và băm mật khẩu khách hàng."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from typing import Any


SESSION_IDLE_SECONDS = 30 * 60
SESSION_ABSOLUTE_SECONDS = 8 * 60 * 60


def hash_password(password: str) -> str:
    """Băm mật khẩu bằng scrypt; chuỗi kết quả chứa salt và tham số để kiểm tra."""
    salt = secrets.token_bytes(16)
    n, r, p = 2**14, 8, 1
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=64
    )
    return "$".join((
        "scrypt",
        str(n),
        str(r),
        str(p),
        base64.urlsafe_b64encode(salt).decode("ascii"),
        base64.urlsafe_b64encode(digest).decode("ascii"),
    ))


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, n_text, r_text, p_text, salt_text, digest_text = encoded.split("$", 5)
        if algorithm != "scrypt":
            return False
        n, r, p = int(n_text), int(r_text), int(p_text)
        if n != 2**14 or r != 8 or p != 1:
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        expected = base64.urlsafe_b64decode(digest_text.encode("ascii"))
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=len(expected)
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, UnicodeError):
        return False


def hash_session_key(session_id: str) -> str:
    """Chỉ lưu hash của bearer session trong các bảng giỏ hàng/đơn khách vãng lai."""
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()


class StoreSessionStore:
    """Store phiên khách hàng/khách vãng lai cho một tiến trình backend."""

    def __init__(
        self,
        idle_seconds: int = SESSION_IDLE_SECONDS,
        absolute_seconds: int = SESSION_ABSOLUTE_SECONDS,
    ):
        self.idle_seconds = max(60, int(idle_seconds))
        self.absolute_seconds = max(300, int(absolute_seconds))
        self._sessions: dict[str, dict[str, Any]] = {}
        self._login_failures: dict[str, tuple[int, float]] = {}
        self._lock = threading.RLock()

    def create(self, customer_code: str | None = None):
        now = time.time()
        session_id = secrets.token_urlsafe(36)
        csrf_token = secrets.token_urlsafe(32)
        record = {
            "customer_code": customer_code,
            "csrf_token": csrf_token,
            "created_at": now,
            "last_seen_at": now,
            "expires_at": now + self.absolute_seconds,
        }
        with self._lock:
            self._sessions[session_id] = record
        return session_id, csrf_token, dict(record)

    def load(self, session_id: str | None):
        if not session_id:
            return None
        now = time.time()
        with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                return None
            if (
                now >= record["expires_at"]
                or now - record["last_seen_at"] >= self.idle_seconds
            ):
                self._sessions.pop(session_id, None)
                return None
            record["last_seen_at"] = now
            return dict(record)

    def attach_customer(self, session_id: str, customer_code: str) -> None:
        with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                raise RuntimeError("Phiên storefront đã hết hạn.")
            record["customer_code"] = customer_code

    def is_login_rate_limited(self, identifier: str, client_ip: str, limit: int = 5) -> bool:
        key = hashlib.sha256(f"{identifier.casefold()}|{client_ip}".encode("utf-8")).hexdigest()
        now = time.time()
        with self._lock:
            record = self._login_failures.get(key)
            if record is None:
                return False
            count, deadline = record
            if now >= deadline:
                self._login_failures.pop(key, None)
                return False
            return count >= limit

    def register_login_failure(self, identifier: str, client_ip: str) -> None:
        key = hashlib.sha256(f"{identifier.casefold()}|{client_ip}".encode("utf-8")).hexdigest()
        now = time.time()
        with self._lock:
            record = self._login_failures.get(key)
            if record is None or now >= record[1]:
                self._login_failures[key] = (1, now + 900)
            else:
                self._login_failures[key] = (record[0] + 1, record[1])

    def clear_login_failures(self, identifier: str, client_ip: str) -> None:
        key = hashlib.sha256(f"{identifier.casefold()}|{client_ip}".encode("utf-8")).hexdigest()
        with self._lock:
            self._login_failures.pop(key, None)

    def rotate(self, old_session_id: str, customer_code: str):
        """Rotate bearer token after authentication to reduce session fixation risk."""
        new_id, csrf, record = self.create(customer_code)
        self.revoke(old_session_id)
        return new_id, csrf, record

    def revoke(self, session_id: str | None) -> None:
        if not session_id:
            return
        with self._lock:
            self._sessions.pop(session_id, None)
