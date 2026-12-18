"""UTC timestamps in the online store and Vietnam's business dates."""

from datetime import date, datetime, time, timedelta, timezone

VIETNAM_TIMEZONE = timezone(timedelta(hours=7), name="Asia/Ho_Chi_Minh")


def as_utc(value: datetime | None) -> datetime | None:
    """SQL Server DATETIME2 stores SYSUTCDATETIME without an offset."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def order_date_bounds(start: date | None, end: date | None) -> tuple[datetime | None, datetime | None]:
    """Convert inclusive local dates to a half-open range for the UTC DATETIME2 index."""
    offset = VIETNAM_TIMEZONE.utcoffset(None)
    lower = None
    if start is not None:
        lower = datetime.min if start == date.min else datetime.combine(start, time.min) - offset
    # A Vietnam day ends at 17:00 UTC on the same calendar date.
    upper = datetime.combine(end, time.min) + (timedelta(days=1) - offset) if end else None
    return lower, upper
