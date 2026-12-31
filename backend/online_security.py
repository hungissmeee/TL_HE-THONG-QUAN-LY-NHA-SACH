"""Customer/guest storefront sessions and password hashing."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from typing import Any


# Storefront sessions expire after seven days of inactivity or seven days total.
SESSION_IDLE_SECONDS = 7 * 24 * 60 * 60
SESSION_ABSOLUTE_SECONDS = 7 * 24 * 60 * 60


def hash_password(password: str) -> str:
    """Hash a customer password with scrypt and a fresh random salt."""
    salt = secrets.token_bytes(16)
    n, r, p = 2**14, 8, 1
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=64
    )
    return "$".join((
        "scrypt", str(n), str(r), str(p),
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
    """Store only the hash of the guest/customer bearer token in SQL."""
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()


class StoreSessionStore:
    """Persistent across workers/restarts when a SQL connection factory is supplied."""

    def __init__(
        self,
        idle_seconds: int = SESSION_IDLE_SECONDS,
        absolute_seconds: int = SESSION_ABSOLUTE_SECONDS,
        connection_factory=None,
    ):
        self.idle_seconds = max(60, int(idle_seconds))
        self.absolute_seconds = max(300, int(absolute_seconds))
        self._sessions: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._connection_factory = connection_factory
        self.persistent = connection_factory is not None

    def _connect(self):
        return self._connection_factory()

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
        if self.persistent:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                cursor.execute("""
                    DELETE TOP (250) FROM dbo.BOOKHUB_STOREFRONT_SESSION
                    WHERE EXPIRES_AT < DATEADD(day, -1, DATEADD(HOUR, 7, SYSUTCDATETIME()));
                """)
                cursor.execute("""
                    INSERT INTO dbo.BOOKHUB_STOREFRONT_SESSION (
                        SESSION_HASH, MAKH, CSRF_TOKEN, CREATED_AT,
                        LAST_SEEN_AT, EXPIRES_AT
                    )
                    VALUES (?, ?, ?, DATEADD(HOUR, 7, SYSUTCDATETIME()), DATEADD(HOUR, 7, SYSUTCDATETIME()),
                            DATEADD(second, ?, DATEADD(HOUR, 7, SYSUTCDATETIME())));
                """, hash_session_key(session_id), customer_code, csrf_token, self.absolute_seconds)
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
                connection.close()
        else:
            with self._lock:
                self._sessions[session_id] = record
        return session_id, csrf_token, dict(record)

    def load(self, session_id: str | None):
        if not session_id:
            return None
        if self.persistent:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                cursor.execute("""
                    UPDATE dbo.BOOKHUB_STOREFRONT_SESSION
                    SET LAST_SEEN_AT = DATEADD(HOUR, 7, SYSUTCDATETIME())
                    OUTPUT INSERTED.MAKH, INSERTED.CSRF_TOKEN,
                           INSERTED.CREATED_AT, INSERTED.LAST_SEEN_AT,
                           INSERTED.EXPIRES_AT
                    WHERE SESSION_HASH = ?
                      AND EXPIRES_AT > DATEADD(HOUR, 7, SYSUTCDATETIME())
                      AND LAST_SEEN_AT >= DATEADD(second, -?, DATEADD(HOUR, 7, SYSUTCDATETIME()));
                """, hash_session_key(session_id), self.idle_seconds)
                row = cursor.fetchone()
                connection.commit()
                if row is None:
                    return None
                now = time.time()
                return {
                    "customer_code": row[0],
                    "csrf_token": row[1],
                    "created_at": row[2],
                    "last_seen_at": row[3],
                    "expires_at": row[4],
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
            if now >= record["expires_at"] or now - record["last_seen_at"] >= self.idle_seconds:
                self._sessions.pop(session_id, None)
                return None
            record["last_seen_at"] = now
            return dict(record)

    def rotate(self, old_session_id: str, customer_code: str):
        """Rotate bearer token after authentication to reduce session fixation risk."""
        new_id, csrf, record = self.create(customer_code)
        self.revoke(old_session_id)
        return new_id, csrf, record

    def revoke(self, session_id: str | None) -> None:
        if not session_id:
            return
        if self.persistent:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "DELETE FROM dbo.BOOKHUB_STOREFRONT_SESSION WHERE SESSION_HASH = ?;",
                    hash_session_key(session_id),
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

    def ping(self) -> None:
        if self.persistent:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                cursor.execute("SELECT TOP (0) SESSION_HASH FROM dbo.BOOKHUB_STOREFRONT_SESSION;")
            finally:
                cursor.close()
                connection.close()
