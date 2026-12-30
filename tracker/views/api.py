"""JSON endpoints used by fetch(). All are session-authenticated and CSRF-protected."""
import json
from datetime import date
from functools import wraps

from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..models import (
    ActivityLog, MonthlyActivity, UserProfile, WeeklyActivity, WeeklyActivityLog,
)
from ..services import analytics, dates, planning


def error(message, status=400):
    return JsonResponse({"ok": False, "error": message}, status=status)


def json_post(view):
    """Require login, POST and a JSON object body; answer errors as JSON."""
    @require_POST
    @wraps(view)
    def wrapper(request):
        if not request.user.is_authenticated:
            return error("Please sign in again.", 401)
        try:
            body = json.loads(request.body)
            assert isinstance(body, dict)
        except (ValueError, AssertionError):
            return error("Invalid request body.")
        return view(request, body)
    return wrapper


def is_id(value):
    return type(value) is int and 0 < value < 2**63


@json_post
def toggle_log(request, body):
    entry_id, completed = body.get("entry_id"), body.get("completed")
    try:
        day = date.fromisoformat(body.get("date", ""))
    except (TypeError, ValueError):
        return error("Invalid date.")
    if not is_id(entry_id) or not isinstance(completed, bool):
        return error("Invalid activity or status.")
    # Filtering by user means other people's records look like they don't exist.
    entry = MonthlyActivity.objects.filter(pk=entry_id, user=request.user).first()
    if not entry:
        return error("Activity not found.", 404)
    profile = planning.profile_for(request.user)
    today = dates.today_for(profile)
    if day > today:
        return error("Future dates cannot be marked.")
    if not entry.is_scheduled(day):
        return error("This activity is not scheduled on that date.")

    with transaction.atomic():
        log, _ = ActivityLog.objects.get_or_create(monthly_activity=entry, date=day)
        if log.is_completed != completed:
            log.is_completed = completed
            log.completed_at = timezone.now() if completed else None
            log.save()

    data = analytics.Dataset(request.user, today)
    return JsonResponse({
        "ok": True,
        "state": "done" if completed else ("open" if day == today else "missed"),
        "data": analytics.payload(data, profile, entry.year, entry.month),
    })


@json_post
def toggle_weekly(request, body):
    task_id, week, completed = (body.get(k) for k in ("task_id", "week", "completed"))
    if not (is_id(task_id) and type(week) is int and isinstance(completed, bool)):
        return error("Invalid request.")
    task = WeeklyActivity.objects.filter(pk=task_id, user=request.user).first()
    if not task:
        return error("Task not found.", 404)
    periods = dates.week_periods(task.year, task.month)
    if not 1 <= week <= len(periods):
        return error("That week does not exist in this month.")
    today = dates.today_for(planning.profile_for(request.user))
    if periods[week - 1][1] > today:
        return error("Future weeks cannot be marked.")
    WeeklyActivityLog.objects.update_or_create(
        weekly_activity=task, week_number=week,
        defaults={"is_completed": completed,
                  "completed_at": timezone.now() if completed else None},
    )
    return JsonResponse({"ok": True})


@json_post
def set_theme(request, body):
    theme = body.get("theme")
    if theme not in dict(UserProfile.THEMES):
        return error("Unknown theme.")
    profile = planning.profile_for(request.user)
    profile.theme = theme
    profile.save(update_fields=["theme"])
    return JsonResponse({"ok": True})
