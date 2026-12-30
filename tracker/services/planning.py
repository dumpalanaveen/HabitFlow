"""Creating, carrying forward, editing and archiving activities."""
from django.core.exceptions import ValidationError
from django.db import transaction

from ..models import (
    Activity, ActivityLog, MonthlyActivity, UserProfile, WeeklyActivity,
)
from .dates import days_in_month, month_bounds

DEFAULT_ACTIVITIES = [
    ("Wake up before 6 AM", "Routine", "#f59e0b"),
    ("Exercise for 30 minutes", "Health", "#10b981"),
    ("Study Data Structures and Algorithms", "Study", "#3b82f6"),
    ("Practice Full-Stack Development", "Study", "#8b5cf6"),
    ("Read books for 20 minutes", "Growth", "#06b6d4"),
    ("Avoid unnecessary social media", "Focus", "#ef4444"),
    ("Sleep before 11 PM", "Health", "#6366f1"),
]


def profile_for(user):
    return UserProfile.objects.get_or_create(user=user)[0]


def running_count(user, year, month):
    """Activities still scheduled through the end of the month."""
    end = month_bounds(year, month)[1]
    return MonthlyActivity.objects.filter(
        user=user, year=year, month=month, end_date=end, activity__is_active=True
    ).count()


def check_limit(user, year, month):
    limit = profile_for(user).activity_limit
    if running_count(user, year, month) >= limit:
        raise ValidationError(
            f"You already have {limit} activities this month. Archive one, "
            "or raise the limit in Settings."
        )


def schedule(activity, year, month, start=None, target=None):
    """Put an activity into a month (idempotent)."""
    first, last = month_bounds(year, month)
    start = start or first
    available = (last - start).days + 1
    entry, _ = MonthlyActivity.objects.get_or_create(
        activity=activity, year=year, month=month,
        defaults={
            "user": activity.user,
            "activity_name_snapshot": activity.name,
            "category_snapshot": activity.category,
            "colour_snapshot": activity.colour,
            "target_days": min(target or available, available),
            "start_date": start,
            "end_date": last,
        },
    )
    return entry


def default_start(year, month, today):
    """Activities added mid-month start today so earlier days are not 'missed'."""
    return today if (year, month) == (today.year, today.month) else None


@transaction.atomic
def create_defaults(user, year, month, today):
    start = default_start(year, month, today)
    for name, category, colour in DEFAULT_ACTIVITIES[:profile_for(user).activity_limit]:
        if running_count(user, year, month) >= profile_for(user).activity_limit:
            break
        activity = Activity.objects.filter(user=user, name=name, is_active=True).first()
        activity = activity or Activity.objects.create(
            user=user, name=name, category=category, colour=colour
        )
        schedule(activity, year, month, start)


def previous_tracked_month(user, year, month):
    """The latest month before (year, month) that has activities."""
    entries = MonthlyActivity.objects.filter(user=user)
    earlier = entries.filter(year__lt=year) | entries.filter(year=year, month__lt=month)
    latest = earlier.order_by("-year", "-month").first()
    return (latest.year, latest.month) if latest else None


@transaction.atomic
def copy_previous(user, year, month):
    """Copy the latest earlier month's running activities. Returns the number added."""
    source = previous_tracked_month(user, year, month)
    if not source:
        return 0
    source_end = month_bounds(*source)[1]
    limit = profile_for(user).activity_limit
    added = 0
    entries = MonthlyActivity.objects.filter(
        user=user, year=source[0], month=source[1],
        end_date=source_end, activity__is_active=True,
    ).select_related("activity")
    for entry in entries:
        if running_count(user, year, month) >= limit:
            break
        if MonthlyActivity.objects.filter(
            activity=entry.activity, year=year, month=month
        ).exists():
            continue
        every_day = entry.target_days >= days_in_month(*source)
        schedule(entry.activity, year, month,
                 target=None if every_day else entry.target_days)
        added += 1
    for task in WeeklyActivity.objects.filter(
        user=user, year=source[0], month=source[1]
    ):
        WeeklyActivity.objects.get_or_create(
            user=user, name=task.name, year=year, month=month
        )
    return added


@transaction.atomic
def save_activity(user, cleaned, year, month, today, activity=None):
    """Create or edit an activity from validated form data.

    Edits update this month and later ones. Past months keep their snapshots.
    """
    if (year, month) < (today.year, today.month) and activity:
        raise ValidationError("Past months are kept as a record and cannot be edited.")
    fields = {k: cleaned[k] for k in ("name", "description", "category", "colour")}
    if activity is None:
        check_limit(user, year, month)
        activity = Activity.objects.create(user=user, **fields)
        schedule(activity, year, month, cleaned["start_date"], cleaned["target_days"])
        return activity

    for key, value in fields.items():
        setattr(activity, key, value)
    activity.save()

    entry = MonthlyActivity.objects.filter(
        activity=activity, year=year, month=month
    ).first()
    if entry:
        start = cleaned["start_date"]
        if ActivityLog.objects.filter(
            monthly_activity=entry, is_completed=True, date__lt=start
        ).exists():
            raise ValidationError(
                "There are completed days before that start date. Choose an earlier one."
            )
        if start > entry.end_date:
            raise ValidationError("The start date is after this activity ended.")
        entry.start_date = start
        entry.target_days = min(cleaned["target_days"], (entry.end_date - start).days + 1)
        entry.save()
    else:
        check_limit(user, year, month)
        schedule(activity, year, month, cleaned["start_date"], cleaned["target_days"])

    # Carry the new labels into current and future months only.
    for later in MonthlyActivity.objects.filter(activity=activity):
        if (later.year, later.month) >= (today.year, today.month):
            later.activity_name_snapshot = activity.name
            later.category_snapshot = activity.category
            later.colour_snapshot = activity.colour
            later.save()
    return activity


@transaction.atomic
def archive(activity, today):
    """Stop scheduling an activity from today without losing any record."""
    activity.is_active = False
    activity.save(update_fields=["is_active"])
    for entry in activity.months.all():
        if (entry.year, entry.month) < (today.year, today.month):
            continue
        done = entry.logs.filter(is_completed=True).order_by("-date").first()
        # Keep today only if it was actually completed.
        last_kept = done.date if done else None
        if (entry.year, entry.month) == (today.year, today.month):
            yesterday = today.fromordinal(today.toordinal() - 1)
            if yesterday >= entry.start_date:
                last_kept = max(last_kept or yesterday, yesterday)
        if last_kept is None:
            entry.delete()  # nothing was ever recorded or due
        else:
            entry.end_date = last_kept
            entry.target_days = min(
                entry.target_days, (last_kept - entry.start_date).days + 1
            )
            entry.save()


@transaction.atomic
def restore(activity, today):
    check_limit(activity.user, today.year, today.month)
    activity.is_active = True
    activity.save(update_fields=["is_active"])
    entry = activity.months.filter(year=today.year, month=today.month).first()
    if entry:
        entry.end_date = month_bounds(today.year, today.month)[1]
        entry.target_days = (entry.end_date - entry.start_date).days + 1
        entry.save()
    else:
        schedule(activity, today.year, today.month, today)
