"""Redis-backed session store; SQL password is encrypted before persistence."""

from __future__ import annotations
import hashlib, json, secrets, time
from typing import Any
from cryptography.fernet import Fernet, InvalidToken

class SessionConfigurationError(RuntimeError):
    pass

def _fernet(key: str) -> Fernet:
    if not key:
        raise SessionConfigurationError("Thiếu BOOKHUB_SESSION_ENCRYPTION_KEY; chưa thể tạo phiên đăng nhập an toàn.")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, TypeError, UnicodeEncodeError) as exc:
        raise SessionConfigurationError("BOOKHUB_SESSION_ENCRYPTION_KEY không hợp lệ.") from exc

def encrypt_sql_password(password: str, key: str) -> str:
    return _fernet(key).encrypt(password.encode("utf-8")).decode("ascii")

def decrypt_sql_password(token: str, key: str) -> str:
    try:
        return _fernet(key).decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeEncodeError) as exc:
        raise SessionConfigurationError("Không thể giải mã thông tin phiên đăng nhập.") from exc

class SessionStore:
    def __init__(self, redis_client: Any, settings: Any):
        self.redis, self.settings = redis_client, settings
    @staticmethod
    def _session_key(session_id: str) -> str:
        return f"bookhub:web:session:{session_id}"
    def create(self, username: str, password: str, principal: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
        now = int(time.time())
        session_id, csrf_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        record = {"username": username, "encrypted_sql_password": encrypt_sql_password(password, self.settings.session_encryption_key), "principal": principal, "csrf_token": csrf_token, "created_at": now, "expires_at": now + self.settings.session_absolute_seconds}
        ttl = min(self.settings.session_idle_seconds, self.settings.session_absolute_seconds)
        self.redis.setex(self._session_key(session_id), ttl, json.dumps(record, ensure_ascii=False))
        return session_id, csrf_token, record
    def load(self, session_id: str) -> dict[str, Any] | None:
        key = self._session_key(session_id)
        raw = self.redis.get(key)
        if raw is None:
            return None
        record = json.loads(raw)
        remaining = int(record.get("expires_at", 0)) - int(time.time())
        if remaining <= 0:
            self.redis.delete(key)
            return None
        self.redis.expire(key, min(self.settings.session_idle_seconds, remaining))
        return record
    def update_principal(self, session_id: str, record: dict[str, Any], principal: dict[str, Any]) -> None:
        record["principal"] = principal
        remaining = int(record.get("expires_at", 0)) - int(time.time())
        if remaining <= 0:
            self.revoke(session_id)
            return
        self.redis.setex(self._session_key(session_id), min(self.settings.session_idle_seconds, remaining), json.dumps(record, ensure_ascii=False))
    def revoke(self, session_id: str) -> None:
        self.redis.delete(self._session_key(session_id))
    @staticmethod
    def _failure_key(username: str, client_ip: str) -> str:
        digest = hashlib.sha256(f"{username.casefold()}|{client_ip}".encode("utf-8")).hexdigest()
        return f"bookhub:web:login-failures:{digest}"
    def is_login_rate_limited(self, username: str, client_ip: str, limit: int = 5) -> bool:
        return int(self.redis.get(self._failure_key(username, client_ip)) or 0) >= limit
    def register_login_failure(self, username: str, client_ip: str) -> None:
        key = self._failure_key(username, client_ip)
        if int(self.redis.incr(key)) == 1:
            self.redis.expire(key, 60)
    def clear_login_failures(self, username: str, client_ip: str) -> None:
        self.redis.delete(self._failure_key(username, client_ip))
