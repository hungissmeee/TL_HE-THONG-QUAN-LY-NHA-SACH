"""Employee SQL-login sessions with an encrypted, SQL Server-backed option.

In production the opaque bearer token is stored only as SHA-256. The SQL
password needed to reconnect under the employee's SQL identity is encrypted
with a Fernet key kept outside the database in the server .env file.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from backend.sql_rate_limit import SqlRateLimiter


class SessionStore:
    """Thread-safe sessions; persistent across workers/restarts when configured."""

    def __init__(
        self,
        settings: Any,
        connection_factory=None,
        encryption_key: str | None = None,
    ):
        self.settings = settings
        self._sessions: dict[str, dict[str, Any]] = {}
        self._login_failures: dict[str, tuple[int, float]] = {}
        self._lock = threading.RLock()
        self._connection_factory = connection_factory
        self._fernet = Fernet(encryption_key.encode("ascii")) if encryption_key else None
        self.persistent = bool(connection_factory and self._fernet)
        self._rate_limiter = SqlRateLimiter(connection_factory) if self.persistent else None

    @staticmethod
    def _session_hash(session_id: str) -> str:
        return hashlib.sha256(session_id.encode("utf-8")).hexdigest()

    @staticmethod
    def _principal_json(principal: dict[str, Any]) -> str:
        # The login is stored once in USERNAME. Never mutate the live principal.
        user = {key: value for key, value in principal["user"].items() if key != "username"}
        return json.dumps({**principal, "user": user}, ensure_ascii=False, separators=(",", ":"))

    def _connect(self):
        return self._connection_factory()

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
        if self.persistent:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                encrypted_password = self._fernet.encrypt(password.encode("utf-8")).decode("ascii")
                cursor.execute("""
                    DELETE TOP (250) FROM dbo.BOOKHUB_WEB_SESSION
                    WHERE EXPIRES_AT < DATEADD(day, -1, SYSUTCDATETIME());
                """)
                cursor.execute("""
                    INSERT INTO dbo.BOOKHUB_WEB_SESSION (
                        SESSION_HASH, USERNAME, SQL_PASSWORD_CIPHER, PRINCIPAL_JSON,
                        CSRF_TOKEN, CREATED_AT, LAST_SEEN_AT, EXPIRES_AT
                    )
                    VALUES (?, ?, ?, ?, ?, SYSUTCDATETIME(), SYSUTCDATETIME(),
                            DATEADD(second, ?, SYSUTCDATETIME()));
                """, self._session_hash(session_id), username, encrypted_password,
                    self._principal_json(principal), csrf_token,
                    self.settings.session_absolute_seconds)
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
                connection.close()
        else:
            with self._lock:
                self._prune_expired_locked(now)
                self._sessions[session_id] = record
        return session_id, csrf_token, dict(record)

    def is_active(self, session_id: str) -> bool:
        """Check a peer's login without extending its idle timeout or loading credentials."""
        if self.persistent:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                cursor.execute("""
                    SELECT 1 FROM dbo.BOOKHUB_WEB_SESSION
                    WHERE SESSION_HASH = ?
                      AND EXPIRES_AT > SYSUTCDATETIME()
                      AND LAST_SEEN_AT >= DATEADD(second, -?, SYSUTCDATETIME());
                """, self._session_hash(session_id), self.settings.session_idle_seconds)
                return cursor.fetchone() is not None
            finally:
                cursor.close()
                connection.close()
        now = time.time()
        with self._lock:
            record = self._sessions.get(session_id)
            return bool(record and now < record["expires_at"]
                        and now - record["last_seen_at"] < self.settings.session_idle_seconds)

    def load(self, session_id: str) -> dict[str, Any] | None:
        if self.persistent:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                cursor.execute("""
                    UPDATE dbo.BOOKHUB_WEB_SESSION
                    SET LAST_SEEN_AT = SYSUTCDATETIME()
                    OUTPUT INSERTED.USERNAME, INSERTED.SQL_PASSWORD_CIPHER,
                           INSERTED.PRINCIPAL_JSON, INSERTED.CSRF_TOKEN,
                           INSERTED.CREATED_AT, INSERTED.LAST_SEEN_AT,
                           INSERTED.EXPIRES_AT
                    WHERE SESSION_HASH = ?
                      AND EXPIRES_AT > SYSUTCDATETIME()
                      AND LAST_SEEN_AT >= DATEADD(second, -?, SYSUTCDATETIME());
                """, self._session_hash(session_id), self.settings.session_idle_seconds)
                row = cursor.fetchone()
                connection.commit()
                if row is None:
                    return None
                try:
                    password = self._fernet.decrypt(str(row[1]).encode("ascii")).decode("utf-8")
                    principal = json.loads(row[2])
                    if not isinstance(principal, dict) or not isinstance(principal.get("user"), dict):
                        raise ValueError("Invalid session principal")
                    principal["user"]["username"] = row[0]
                except (InvalidToken, ValueError, TypeError, UnicodeError) as exc:
                    self.revoke(session_id)
                    raise RuntimeError("Không thể giải mã phiên đăng nhập. Kiểm tra BOOKSTORE_SESSION_ENCRYPTION_KEY.") from exc
                now = time.time()
                return {
                    "username": row[0],
                    "sql_password": password,
                    "principal": principal,
                    "csrf_token": row[3],
                    "created_at": row[4],
                    "last_seen_at": row[5],
                    "expires_at": row[6],
                }
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
                connection.close()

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
        if self.persistent:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                cursor.execute("""
                    UPDATE dbo.BOOKHUB_WEB_SESSION
                    SET PRINCIPAL_JSON = ?, LAST_SEEN_AT = SYSUTCDATETIME()
                    OUTPUT INSERTED.SESSION_HASH
                    WHERE SESSION_HASH = ? AND EXPIRES_AT > SYSUTCDATETIME();
                """, self._principal_json(principal), self._session_hash(session_id))
                if cursor.fetchone() is None:
                    raise RuntimeError("Phiên đăng nhập đã hết hạn.")
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
                connection.close()
        else:
            with self._lock:
                stored = self._sessions.get(session_id)
                if stored is not None:
                    stored["principal"] = principal
        record["principal"] = principal

    def rotate_sql_password(self, session_id: str, record: dict[str, Any], new_password: str, principal: dict[str, Any]) -> None:
        if self.persistent:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                encrypted_password = self._fernet.encrypt(new_password.encode("utf-8")).decode("ascii")
                cursor.execute("""
                    UPDATE dbo.BOOKHUB_WEB_SESSION
                    SET SQL_PASSWORD_CIPHER = ?, PRINCIPAL_JSON = ?,
                        LAST_SEEN_AT = SYSUTCDATETIME()
                    OUTPUT INSERTED.USERNAME
                    WHERE SESSION_HASH = ? AND EXPIRES_AT > SYSUTCDATETIME();
                """, encrypted_password, self._principal_json(principal), self._session_hash(session_id))
                current = cursor.fetchone()
                if current is None:
                    raise RuntimeError("Phiên đăng nhập đã hết hạn.")
                cursor.execute("""
                    DELETE FROM dbo.BOOKHUB_WEB_SESSION
                    WHERE USERNAME = ? AND SESSION_HASH <> ?;
                """, current[0], self._session_hash(session_id))
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
                connection.close()
        else:
            with self._lock:
                stored = self._sessions.get(session_id)
                if stored is None:
                    raise RuntimeError("Phiên đăng nhập đã hết hạn.")
                stored["sql_password"] = new_password
                stored["principal"] = principal
                for sid, other in list(self._sessions.items()):
                    if sid != session_id and other["username"].casefold() == stored["username"].casefold():
                        del self._sessions[sid]
        record["sql_password"] = new_password
        record["principal"] = principal

    def revoke(self, session_id: str) -> None:
        if self.persistent:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "DELETE FROM dbo.BOOKHUB_WEB_SESSION WHERE SESSION_HASH = ?;",
                    self._session_hash(session_id),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
                connection.close()
        else:
            with self._lock:
                self._sessions.pop(session_id, None)

    @staticmethod
    def _failure_identity(username: str, client_ip: str) -> str:
        return f"{username.casefold()}|{client_ip}"

    def is_login_rate_limited(self, username: str, client_ip: str, limit: int = 5) -> bool:
        identity = self._failure_identity(username, client_ip)
        if self._rate_limiter:
            return self._rate_limiter.is_limited(
                "staff-login", identity, limit=limit, window_seconds=900
            )
        key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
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
        identity = self._failure_identity(username, client_ip)
        if self._rate_limiter:
            self._rate_limiter.register_failure(
                "staff-login", identity, limit=5, window_seconds=900, block_seconds=900
            )
            return
        key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        now = time.time()
        with self._lock:
            current = self._login_failures.get(key)
            if current is None or now >= current[1]:
                # Keep the short in-memory window used by local unit tests.
                # Production uses the shared SQL limiter above (15 minutes).
                self._login_failures[key] = (1, now + 60)
            else:
                self._login_failures[key] = (current[0] + 1, current[1])

    def clear_login_failures(self, username: str, client_ip: str) -> None:
        identity = self._failure_identity(username, client_ip)
        if self._rate_limiter:
            self._rate_limiter.clear("staff-login", identity)
            return
        key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        with self._lock:
            self._login_failures.pop(key, None)

    def ping(self) -> None:
        if self.persistent:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                cursor.execute("SELECT TOP (0) SESSION_HASH FROM dbo.BOOKHUB_WEB_SESSION;")
            finally:
                cursor.close()
                connection.close()
            self._rate_limiter.ping()
