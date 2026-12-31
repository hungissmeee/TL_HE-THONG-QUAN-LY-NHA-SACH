"""BookHub uses Vietnam wall time in SQL and an explicit +07:00 offset for events."""

from datetime import date, datetime, time, timedelta, timezone

# Fixed year-round, including on Windows installations without IANA tzdata.
VIETNAM_TIMEZONE = timezone(timedelta(hours=7), name="Asia/Ho_Chi_Minh")


def vietnam_now() -> datetime:
    return datetime.now(VIETNAM_TIMEZONE)


def as_vietnam_time(value: datetime | str | None) -> datetime | None:
    """Label a local SQL DATETIME/DATETIME2 or convert an offset-aware instant."""
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if value.tzinfo is None:
        return value.replace(tzinfo=VIETNAM_TIMEZONE)
    return value.astimezone(VIETNAM_TIMEZONE)


def vietnam_fields(record: dict, *fields: str) -> dict:
    """Add offsets only to event fields, leaving dates and clock-only fields intact."""
    result = record.copy()
    for key in fields:
        if isinstance(result.get(key), datetime):
            result[key] = as_vietnam_time(result[key])
    return result


def order_date_bounds(start: date | None, end: date | None) -> tuple[datetime | None, datetime | None]:
    """Inclusive Vietnam dates become [midnight, next midnight) on the SQL index."""
    lower = datetime.combine(start, time.min) if start else None
    # The largest SQL date has no representable successor.
    upper = datetime.combine(end + timedelta(days=1), time.min) if end and end < date.max else None
    return lower, upper
