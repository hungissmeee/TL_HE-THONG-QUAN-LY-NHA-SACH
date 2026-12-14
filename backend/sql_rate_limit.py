"""Shared SQL Server-backed rate limits for all API workers.

Only one-way hashes of bucket identities are stored; raw IPs, emails and order
lookup details never enter the rate-limit table.
"""
from __future__ import annotations

import hashlib
import threading
from collections.abc import Iterable
from datetime import timedelta


def _hash_bucket(category: str, identity: str) -> str:
    raw = f"{category.casefold()}|{identity.casefold()}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class SqlRateLimiter:
    def __init__(self, connection_factory):
        self.connection_factory = connection_factory
        self._cleanup_count = 0
        self._cleanup_lock = threading.Lock()

    def _cleanup_if_needed(self, cursor) -> None:
        with self._cleanup_lock:
            self._cleanup_count += 1
            should_cleanup = self._cleanup_count >= 500
            if should_cleanup:
                self._cleanup_count = 0
        if should_cleanup:
            cursor.execute("""
                DELETE TOP (500) FROM dbo.BOOKHUB_RATE_LIMIT
                WHERE UPDATED_AT < DATEADD(day, -30, SYSUTCDATETIME());
            """)

    def _connect(self):
        return self.connection_factory()

    def is_limited(
        self, category: str, identity: str, *, limit: int, window_seconds: int
    ) -> bool:
        connection = self._connect()
        cursor = connection.cursor()
        try:
            cursor.execute("""
                SELECT ATTEMPTS, WINDOW_STARTED_AT, BLOCKED_UNTIL
                FROM dbo.BOOKHUB_RATE_LIMIT
                WHERE BUCKET_HASH = ? AND BUCKET_TYPE = ?;
            """, _hash_bucket(category, identity), category)
            row = cursor.fetchone()
            if row is None:
                return False
            cursor.execute("SELECT SYSUTCDATETIME();")
            now = cursor.fetchone()[0]
            if row[2] is not None and row[2] > now:
                return True
            return row[1] >= now - timedelta(seconds=window_seconds) and int(row[0]) >= limit
        finally:
            cursor.close()
            connection.close()

    def register_failure(
        self, category: str, identity: str, *,
        limit: int, window_seconds: int, block_seconds: int,
    ) -> None:
        key = _hash_bucket(category, identity)
        connection = self._connect()
        cursor = connection.cursor()
        try:
            cursor.execute("""
                SELECT ATTEMPTS, WINDOW_STARTED_AT
                FROM dbo.BOOKHUB_RATE_LIMIT WITH (UPDLOCK, HOLDLOCK)
                WHERE BUCKET_HASH = ?;
            """, key)
            row = cursor.fetchone()
            if row is None:
                cursor.execute("""
                    INSERT INTO dbo.BOOKHUB_RATE_LIMIT
                        (BUCKET_HASH, BUCKET_TYPE, ATTEMPTS, WINDOW_STARTED_AT,
                         BLOCKED_UNTIL, UPDATED_AT)
                    VALUES (?, ?, 1, SYSUTCDATETIME(), NULL, SYSUTCDATETIME());
                """, key, category)
            else:
                cursor.execute("""
                    UPDATE dbo.BOOKHUB_RATE_LIMIT
                    SET ATTEMPTS = CASE
                            WHEN WINDOW_STARTED_AT < DATEADD(second, -?, SYSUTCDATETIME())
                            THEN 1 ELSE ATTEMPTS + 1 END,
                        WINDOW_STARTED_AT = CASE
                            WHEN WINDOW_STARTED_AT < DATEADD(second, -?, SYSUTCDATETIME())
                            THEN SYSUTCDATETIME() ELSE WINDOW_STARTED_AT END,
                        BLOCKED_UNTIL = CASE
                            WHEN WINDOW_STARTED_AT < DATEADD(second, -?, SYSUTCDATETIME())
                            THEN NULL
                            WHEN ATTEMPTS + 1 >= ?
                            THEN DATEADD(second, ?, SYSUTCDATETIME())
                            ELSE BLOCKED_UNTIL END,
                        UPDATED_AT = SYSUTCDATETIME()
                    WHERE BUCKET_HASH = ?;
                """, window_seconds, window_seconds, window_seconds,
                    limit, block_seconds, key)
            self._cleanup_if_needed(cursor)
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
            connection.close()

    def clear(self, category: str, identity: str) -> None:
        connection = self._connect()
        cursor = connection.cursor()
        try:
            cursor.execute("""
                DELETE FROM dbo.BOOKHUB_RATE_LIMIT
                WHERE BUCKET_HASH = ? AND BUCKET_TYPE = ?;
            """, _hash_bucket(category, identity), category)
            self._cleanup_if_needed(cursor)
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
            connection.close()

    def consume_buckets(
        self,
        buckets: Iterable[tuple[str, str, int, int]],
        *,
        block_seconds: int = 900,
    ) -> bool:
        """Atomically consume every bucket; return True when the request is blocked.

        A bucket tuple is (category, identity, maximum_attempts, window_seconds).
        A request increments all buckets only when none is already exhausted.
        """
        normalized = sorted(
            (
                _hash_bucket(category, identity),
                category,
                int(limit),
                int(window),
            )
            for category, identity, limit, window in buckets
        )
        connection = self._connect()
        cursor = connection.cursor()
        try:
            current = []
            for key, category, limit, window in normalized:
                cursor.execute("""
                    SELECT ATTEMPTS, WINDOW_STARTED_AT, BLOCKED_UNTIL
                    FROM dbo.BOOKHUB_RATE_LIMIT WITH (UPDLOCK, HOLDLOCK)
                    WHERE BUCKET_HASH = ?;
                """, key)
                row = cursor.fetchone()
                cursor.execute("SELECT SYSUTCDATETIME();")
                now = cursor.fetchone()[0]
                if row is not None:
                    blocked = row[2] is not None and row[2] > now
                    active_window = row[1] >= now - timedelta(seconds=window)
                    blocked = blocked or (active_window and int(row[0]) >= limit)
                    if blocked:
                        connection.commit()
                        return True
                current.append((key, category, limit, window, row, now))

            for key, category, limit, window, row, _now in current:
                if row is None:
                    cursor.execute("""
                        INSERT INTO dbo.BOOKHUB_RATE_LIMIT
                            (BUCKET_HASH, BUCKET_TYPE, ATTEMPTS, WINDOW_STARTED_AT,
                             BLOCKED_UNTIL, UPDATED_AT)
                        VALUES (?, ?, 1, SYSUTCDATETIME(), NULL, SYSUTCDATETIME());
                    """, key, category)
                else:
                    cursor.execute("""
                        UPDATE dbo.BOOKHUB_RATE_LIMIT
                        SET ATTEMPTS = CASE
                                WHEN WINDOW_STARTED_AT < DATEADD(second, -?, SYSUTCDATETIME())
                                THEN 1 ELSE ATTEMPTS + 1 END,
                            WINDOW_STARTED_AT = CASE
                                WHEN WINDOW_STARTED_AT < DATEADD(second, -?, SYSUTCDATETIME())
                                THEN SYSUTCDATETIME() ELSE WINDOW_STARTED_AT END,
                            BLOCKED_UNTIL = CASE
                                WHEN WINDOW_STARTED_AT < DATEADD(second, -?, SYSUTCDATETIME())
                                THEN NULL
                                WHEN ATTEMPTS + 1 >= ?
                                THEN DATEADD(second, ?, SYSUTCDATETIME())
                                ELSE BLOCKED_UNTIL END,
                            UPDATED_AT = SYSUTCDATETIME()
                        WHERE BUCKET_HASH = ?;
                    """, window, window, window, limit, block_seconds, key)
            self._cleanup_if_needed(cursor)
            connection.commit()
            return False
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
            connection.close()

    def ping(self) -> None:
        connection = self._connect()
        cursor = connection.cursor()
        try:
            cursor.execute("SELECT TOP (0) BUCKET_HASH FROM dbo.BOOKHUB_RATE_LIMIT;")
        finally:
            cursor.close()
            connection.close()
