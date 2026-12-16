"""Taipei calendar boundaries and UTC persistence shared by jobs and analytics."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

TAIPEI = ZoneInfo("Asia/Taipei")


def parse_recorded_at(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    try:
        if len(value) == 10:
            result = datetime.combine(date.fromisoformat(value), time.min, TAIPEI)
        else:
            result = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if result.tzinfo is None:
                raise ValueError("A timestamp needs a timezone offset")
        return result.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ValueError("recorded_at 必須是 YYYY-MM-DD 或含時區的 ISO 日期時間") from exc


def day_bounds(start: date | None, end: date | None):
    if start and end and start > end:
        raise ValueError("開始日期不能晚於結束日期")
    try:
        return (
            datetime.combine(start, time.min, TAIPEI).astimezone(timezone.utc) if start else None,
            datetime.combine(end + timedelta(days=1), time.min, TAIPEI).astimezone(timezone.utc) if end else None,
        )
    except (ValueError, OverflowError) as exc:
        raise ValueError("日期超出可查詢範圍。") from exc


def aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
