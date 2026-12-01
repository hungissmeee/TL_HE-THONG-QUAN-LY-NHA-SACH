"""Redis-backed session store; SQL password is encrypted before persistence."""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from typing import Any

from cryptography.fernet import Fernet, InvalidToken


class SessionConfigurationError(RuntimeError):
    """Missing or invalid encryption configuration."""


class SessionStoreError(RuntimeError):
    """Session data could not be serialized or persisted safely."""


def _fernet(key: str) -> Fernet:
    if not key:
        raise SessionConfigurationError(
            "Thiếu BOOKSTORE_SESSION_ENCRYPTION_KEY; chưa thể tạo phiên đăng nhập an toàn."
        )
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, TypeError, UnicodeEncodeError) as exc:
        raise SessionConfigurationError(
            "BOOKSTORE_SESSION_ENCRYPTION_KEY không hợp lệ."
        ) from exc


def encrypt_sql_password(password: str, key: str) -> str:
    return _fernet(key).encrypt(password.encode("utf-8")).decode("ascii")


def decrypt_sql_password(token: str, key: str) -> str:
    try:
        return _fernet(key).decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeEncodeError) as exc:
        raise SessionConfigurationError(
            "Không thể giải mã thông tin phiên đăng nhập."
        ) from exc


class SessionStore:
    def __init__(self, redis_client: Any, settings: Any):
        self.redis = redis_client
        self.settings = settings

    @staticmethod
    def _session_key(session_id: str) -> str:
        return f"bookstore:web:session:{session_id}"

    def _write(self, session_id: str, record: dict[str, Any]) -> None:
        remaining = int(record.get("expires_at", 0)) - int(time.time())
        if remaining <= 0:
            self.revoke(session_id)
            return
        ttl = min(self.settings.session_idle_seconds, remaining)
        self.redis.setex(
            self._session_key(session_id),
            ttl,
            json.dumps(record, ensure_ascii=False),
        )

    def create(
        self, username: str, password: str, principal: dict[str, Any]
    ) -> tuple[str, str, dict[str, Any]]:
        now = int(time.time())
        session_id = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(32)
        record = {
            "username": username,
            "encrypted_sql_password": encrypt_sql_password(
                password, self.settings.session_encryption_key
            ),
            "principal": principal,
            "csrf_token": csrf_token,
            "created_at": now,
            "expires_at": now + self.settings.session_absolute_seconds,
        }
        self._write(session_id, record)
        return session_id, csrf_token, record

    def load(self, session_id: str) -> dict[str, Any] | None:
        key = self._session_key(session_id)
        raw = self.redis.get(key)
        if raw is None:
            return None
        try:
            record = json.loads(raw)
            if not isinstance(record, dict):
                raise ValueError("Session record must be an object.")
            if not record.get("username") or not record.get("encrypted_sql_password"):
                raise ValueError("Session record is incomplete.")
            remaining = int(record.get("expires_at", 0)) - int(time.time())
        except (TypeError, ValueError, json.JSONDecodeError):
            self.redis.delete(key)
            return None
        if remaining <= 0:
            self.redis.delete(key)
            return None
        self.redis.expire(key, min(self.settings.session_idle_seconds, remaining))
        return record

    def update_principal(
        self, session_id: str, record: dict[str, Any], principal: dict[str, Any]
    ) -> None:
        record["principal"] = principal
        self._write(session_id, record)

    def rotate_sql_password(
        self,
        session_id: str,
        record: dict[str, Any],
        new_password: str,
        principal: dict[str, Any],
    ) -> None:
        record["encrypted_sql_password"] = encrypt_sql_password(
            new_password, self.settings.session_encryption_key
        )
        record["principal"] = principal
        self._write(session_id, record)

    def revoke(self, session_id: str) -> None:
        self.redis.delete(self._session_key(session_id))

    @staticmethod
    def _failure_key(username: str, client_ip: str) -> str:
        digest = hashlib.sha256(
            f"{username.casefold()}|{client_ip}".encode("utf-8")
        ).hexdigest()
        return f"bookstore:web:login-failures:{digest}"

    def is_login_rate_limited(
        self, username: str, client_ip: str, limit: int = 5
    ) -> bool:
        return int(self.redis.get(self._failure_key(username, client_ip)) or 0) >= limit

    def register_login_failure(self, username: str, client_ip: str) -> None:
        key = self._failure_key(username, client_ip)
        if int(self.redis.incr(key)) == 1:
            self.redis.expire(key, 60)

    def clear_login_failures(self, username: str, client_ip: str) -> None:
        self.redis.delete(self._failure_key(username, client_ip))
