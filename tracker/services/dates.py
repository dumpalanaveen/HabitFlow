"""Calendar helpers."""
import calendar
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings

MIN_YEAR, MAX_YEAR = 2000, 2100


def profile_zone(profile):
    try:
        return ZoneInfo(profile.timezone)
    except (KeyError, ValueError):
        return ZoneInfo(settings.TIME_ZONE)


def today_for(profile):
    return datetime.now(profile_zone(profile)).date()


def next_midnight_ms(profile, today):
    tomorrow = today + timedelta(days=1)
    midnight = datetime.combine(tomorrow, datetime.min.time(), profile_zone(profile))
    return int(midnight.timestamp() * 1000)


def is_valid_month(year, month):
    return MIN_YEAR <= year <= MAX_YEAR and 1 <= month <= 12


def days_in_month(year, month):
    return calendar.monthrange(year, month)[1]


def month_bounds(year, month):
    return date(year, month, 1), date(year, month, days_in_month(year, month))


def month_dates(year, month):
    return [date(year, month, d) for d in range(1, days_in_month(year, month) + 1)]


def shift_month(year, month, offset):
    index = year * 12 + (month - 1) + offset
    return index // 12, index % 12 + 1


def month_label(year, month):
    return f"{calendar.month_name[month]} {year}"


def week_periods(year, month):
    """Days 1-7, 8-14, 15-21, 22-28 and, when the month has them, 29 onwards."""
    last = days_in_month(year, month)
    return [
        (number, date(year, month, first), date(year, month, min(first + 6, last)))
        for number, first in enumerate((1, 8, 15, 22, 29), start=1)
        if first <= last
    ]


def date_range(start, end):
    while start <= end:
        yield start
        start += timedelta(days=1)
