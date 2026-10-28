from datetime import UTC, datetime, timedelta


def utc_now() -> datetime:
    return datetime.now(UTC)


def to_iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def from_iso(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def days_ago(now: datetime, days: float) -> datetime:
    return now - timedelta(days=days)


def hours_between(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds() / 3600
