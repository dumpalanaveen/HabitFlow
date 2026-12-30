"""All performance calculations. The server is the only source of these numbers.

Terms used throughout:
  scheduled  an (activity, day) pair between the entry's start and end dates
  elapsed    a scheduled pair dated today or earlier
  completed  an elapsed pair that is ticked
  missed     an elapsed pair before today that is not ticked
  pending    a pair dated today that is not ticked yet
"""
import calendar
from collections import defaultdict
from datetime import timedelta

from ..models import ActivityLog, MonthlyActivity, WeeklyActivity
from .dates import (
    date_range, month_bounds, month_dates, month_label, shift_month, week_periods,
)


def percentage(part, whole):
    """Percentage to one decimal place, or None when there is nothing to measure."""
    return round(part * 100 / whole, 1) if whole else None


def streaks(days, today):
    """Return (current, longest) streak from {date: success} for scheduled days.

    Streaks count consecutive calendar days, so a past day that is missing or
    failed ends the run. Today only adds to a run: while unfinished it does not
    break it. Future days are ignored.
    """
    current = longest = 0
    previous = None
    for day in sorted(d for d in days if d <= today):
        if previous and (day - previous).days > 1:
            current = 0
        if days[day]:
            current += 1
            longest = max(longest, current)
        elif day < today:
            current = 0
        previous = day
    # A run that ended before yesterday is no longer current.
    if previous and previous < today - timedelta(days=1):
        current = 0
    return current, longest


class Dataset:
    """A user's tracking records, loaded once with two queries."""

    def __init__(self, user, today):
        self.user = user
        self.today = today
        self.entries = list(
            MonthlyActivity.objects.filter(user=user).select_related("activity")
        )
        self.done = set(
            ActivityLog.objects.filter(
                monthly_activity__user=user, is_completed=True
            ).values_list("monthly_activity_id", "date")
        )
        self.by_month = defaultdict(list)
        self.by_activity = defaultdict(list)
        for entry in self.entries:
            self.by_month[(entry.year, entry.month)].append(entry)
            self.by_activity[entry.activity_id].append(entry)

    def is_done(self, entry, day):
        return day <= self.today and (entry.id, day) in self.done

    def activity_days(self, activity_id, start=None, end=None):
        """{date: completed} for one activity across all months."""
        return {
            day: self.is_done(entry, day)
            for entry in self.by_activity[activity_id]
            for day in date_range(entry.start_date, min(entry.end_date, self.today))
            if (not start or day >= start) and (not end or day <= end)
        }

    def day_counts(self, year, month, day):
        scheduled = [e for e in self.by_month[(year, month)] if e.is_scheduled(day)]
        return len(scheduled), sum(self.is_done(e, day) for e in scheduled)

    def perfect_days(self, start=None, end=None):
        """{date: is_perfect} for every elapsed day that had something scheduled."""
        totals = defaultdict(lambda: [0, 0])
        for entry in self.entries:
            for day in date_range(entry.start_date, min(entry.end_date, self.today)):
                if (not start or day >= start) and (not end or day <= end):
                    totals[day][0] += 1
                    totals[day][1] += self.is_done(entry, day)
        return {day: done == total for day, (total, done) in totals.items()}

    def entry_stats(self, entry, start, end):
        """Counts for one entry between two dates (inclusive)."""
        start, end = max(start, entry.start_date), min(end, entry.end_date)
        days = list(date_range(start, end))
        elapsed = [d for d in days if d <= self.today]
        completed = sum(self.is_done(entry, d) for d in elapsed)
        pending = int(self.today in elapsed and not self.is_done(entry, self.today))
        return {
            "scheduled": len(days),
            "elapsed": len(elapsed),
            "completed": completed,
            "missed": len(elapsed) - completed - pending,
            "pending": pending,
        }

    def totals(self, year, month):
        start, end = month_bounds(year, month)
        result = dict.fromkeys(
            ("scheduled", "elapsed", "completed", "missed", "pending"), 0
        )
        for entry in self.by_month[(year, month)]:
            for key, value in self.entry_stats(entry, start, end).items():
                result[key] += value
        result["percentage"] = percentage(result["completed"], result["elapsed"])
        return result


def _ranked(rows):
    """(best, worst) activity names; worst is omitted when everything ties."""
    measured = [r for r in rows if r["percentage"] is not None]
    if not measured:
        return None, None
    best = max(measured, key=lambda r: r["percentage"])
    worst = min(measured, key=lambda r: r["percentage"])
    if best["percentage"] == worst["percentage"]:
        worst = None
    return best, worst


def _short(row):
    return {"name": row["name"], "percentage": row["percentage"]} if row else None


def activity_rows(data, year, month):
    start, end = month_bounds(year, month)
    rows = []
    for entry in data.by_month[(year, month)]:
        stats = data.entry_stats(entry, start, end)
        current, longest = streaks(data.activity_days(entry.activity_id), data.today)
        _, month_longest = streaks(
            data.activity_days(entry.activity_id, start, end), data.today
        )
        rows.append({
            "entry_id": entry.id,
            "activity_id": entry.activity_id,
            "name": entry.activity_name_snapshot,
            "category": entry.category_snapshot,
            "colour": entry.colour_snapshot,
            "target": entry.target_days,
            **stats,
            "percentage": percentage(stats["completed"], stats["elapsed"]),
            "target_percentage": min(
                percentage(stats["completed"], entry.target_days), 100
            ),
            "remaining_scheduled": stats["scheduled"] - stats["elapsed"]
            + stats["pending"],
            "current_streak": current,
            "longest_streak": longest,
            "month_longest_streak": month_longest,
        })
    return rows


def day_rows(data, year, month):
    rows = []
    for day in month_dates(year, month):
        scheduled, completed = data.day_counts(year, month, day)
        future = day > data.today
        missed = scheduled - completed if day < data.today else 0
        rows.append({
            "date": day.isoformat(),
            "day": day.day,
            "weekday": calendar.day_abbr[day.weekday()],
            "scheduled": scheduled,
            "completed": completed,
            "missed": missed,
            "incomplete": 0 if future else scheduled - completed,
            "future": future,
            "percentage": None if future else percentage(completed, scheduled),
            "perfect": bool(scheduled) and not future and completed == scheduled,
        })
    return rows


def week_rows(data, year, month):
    weeks, previous = [], None
    for number, start, end in week_periods(year, month):
        totals = dict.fromkeys(
            ("scheduled", "elapsed", "completed", "missed", "pending"), 0
        )
        per_activity = []
        for entry in data.by_month[(year, month)]:
            stats = data.entry_stats(entry, start, end)
            for key in totals:
                totals[key] += stats[key]
            per_activity.append({
                "name": entry.activity_name_snapshot,
                "percentage": percentage(stats["completed"], stats["elapsed"]),
            })
        score = percentage(totals["completed"], totals["elapsed"])
        best, _ = _ranked(per_activity)
        change = None
        if score is not None and previous is not None:
            change = round(score - previous, 1)
        weeks.append({
            "number": number,
            "start": start.day,
            "end": end.day,
            **totals,
            "percentage": score,
            "best": _short(best) if best and best["percentage"] > 0 else None,
            "change": change,
            "complete": end < data.today,
        })
        previous = score
    return weeks


def month_analytics(data, profile, year, month):
    start, end = month_bounds(year, month)
    today = data.today
    activities = activity_rows(data, year, month)
    days = day_rows(data, year, month)
    totals = data.totals(year, month)
    best, worst = _ranked(activities)

    current_perfect, longest_perfect = streaks(data.perfect_days(), today)
    _, month_longest_perfect = streaks(data.perfect_days(start, end), today)

    # Consistency is judged on each activity's whole history.
    consistency = []
    for entry in data.by_month[(year, month)]:
        history = data.activity_days(entry.activity_id)
        history = {d: ok for d, ok in history.items() if ok or d < today}
        consistency.append({
            "name": entry.activity_name_snapshot,
            "percentage": percentage(sum(history.values()), len(history)),
        })
    steady, unsteady = _ranked(consistency)

    if (year, month) == (today.year, today.month):
        remaining = (end - today).days
    else:
        remaining = end.day if start > today else 0

    return {
        "year": year,
        "month": month,
        "label": month_label(year, month),
        "today": today.isoformat(),
        "is_current": (year, month) == (today.year, today.month),
        "is_future": start > today,
        "remaining_days": remaining,
        "totals": totals,
        "grade": profile.grade_for(totals["percentage"]),
        "activities": activities,
        "days": days,
        "weeks": week_rows(data, year, month),
        "best": _short(best),
        "worst": _short(worst),
        "streaks": {
            "current_perfect": current_perfect,
            "longest_perfect": longest_perfect,
            "month_longest_perfect": month_longest_perfect,
            "month_longest_activity": max(
                (a["month_longest_streak"] for a in activities), default=0
            ),
            "current_activity": max(
                (a["current_streak"] for a in activities), default=0
            ),
            "longest_activity": max(
                (a["longest_streak"] for a in activities), default=0
            ),
            "perfect_days": sum(d["perfect"] for d in days),
            "total_perfect_days": sum(data.perfect_days().values()),
            "most_consistent": _short(steady),
            "least_consistent": _short(unsteady),
        },
    }


def history(data, profile):
    """One summary per tracked month up to the current one, oldest first."""
    now = (data.today.year, data.today.month)
    result = []
    for year, month in sorted(k for k, v in data.by_month.items() if v and k <= now):
        totals = data.totals(year, month)
        start, end = month_bounds(year, month)
        result.append({
            "year": year,
            "month": month,
            "label": month_label(year, month),
            **totals,
            "grade": profile.grade_for(totals["percentage"]),
            "perfect_days": sum(data.perfect_days(start, end).values()),
        })
    return result


def heatmap(data, year, month, months=12):
    """Daily scores for the 12 months ending with the selected month."""
    first_year, first_month = shift_month(year, month, -(months - 1))
    start = month_bounds(first_year, first_month)[0]
    end = month_bounds(year, month)[1]
    cells = []
    for day in date_range(start, end):
        scheduled, completed = data.day_counts(day.year, day.month, day)
        cells.append({
            "date": day.isoformat(),
            "scheduled": scheduled,
            "completed": completed,
            "percentage": None if day > data.today
            else percentage(completed, scheduled),
        })
    return cells


def weekly_tasks(data, year, month):
    periods = week_periods(year, month)
    tasks = WeeklyActivity.objects.filter(
        user=data.user, year=year, month=month
    ).prefetch_related("logs")
    rows = []
    for task in tasks:
        done = {log.week_number for log in task.logs.all() if log.is_completed}
        rows.append({
            "id": task.id,
            "name": task.name,
            "weeks": [
                {
                    "number": number,
                    "exists": number <= len(periods),
                    "done": number in done,
                    "future": number <= len(periods)
                    and periods[number - 1][1] > data.today,
                }
                for number in range(1, 6)
            ],
        })
    return rows


def payload(data, profile, year, month):
    """Everything the interactive pages need, as JSON-safe values."""
    today = data.today
    today_items = [
        {
            "entry_id": e.id,
            "name": e.activity_name_snapshot,
            "category": e.category_snapshot,
            "colour": e.colour_snapshot,
            "done": data.is_done(e, today),
        }
        for e in data.by_month[(today.year, today.month)]
        if e.is_scheduled(today)
    ]
    done = sum(item["done"] for item in today_items)
    return {
        "month": month_analytics(data, profile, year, month),
        "today": {
            "date": today.isoformat(),
            "items": today_items,
            "scheduled": len(today_items),
            "completed": done,
            "remaining": len(today_items) - done,
            "percentage": percentage(done, len(today_items)),
        },
        "history": history(data, profile),
        "heatmap": heatmap(data, year, month),
    }
