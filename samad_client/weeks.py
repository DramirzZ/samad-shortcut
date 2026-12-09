"""محاسبه‌ی شروع هفته (شنبه) به وقت تهران."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TEHRAN = ZoneInfo("Asia/Tehran")


def current_week_start(today: date | None = None) -> date:
    """شنبه‌ی همین هفته (امروز اگر شنبه باشد)."""
    today = today or datetime.now(TEHRAN).date()
    return today - timedelta(days=(today.weekday() - 5) % 7)  # شنبه = 5 در پایتون


def default_week_starts(today: date | None = None) -> list[date]:
    """[شنبه‌ی هفته‌ی جاری، شنبه‌ی هفته‌ی آینده]."""
    cur = current_week_start(today)
    return [cur, cur + timedelta(days=7)]
