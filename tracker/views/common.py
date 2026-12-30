"""Helpers shared by the views."""
import calendar

from django.http import Http404

from ..services import dates, planning
from ..services.analytics import Dataset


def context_for(request, year=None, month=None):
    """Profile, today, the selected month and its navigation links."""
    profile = planning.profile_for(request.user)
    today = dates.today_for(profile)
    try:
        year = int(year or request.GET.get("year") or today.year)
        month = int(month or request.GET.get("month") or today.month)
    except ValueError:
        raise Http404("Invalid month.")
    if not dates.is_valid_month(year, month):
        raise Http404("Invalid month.")

    # Optional preference: carry activities into a brand-new current month.
    if (profile.auto_carry_forward and (year, month) == (today.year, today.month)
            and not request.user.monthly_activities.filter(
                year=year, month=month).exists()):
        planning.copy_previous(request.user, year, month)

    previous, following = (dates.shift_month(year, month, n) for n in (-1, 1))
    return {
        "profile": profile,
        "today": today,
        "refresh_at": dates.next_midnight_ms(profile, today),
        "follow_current": (year, month) == (today.year, today.month),
        "year": year,
        "month": month,
        "month_label": dates.month_label(year, month),
        "month_choices": [(i, calendar.month_name[i]) for i in range(1, 13)],
        "year_choices": range(
            max(dates.MIN_YEAR, min(year, today.year) - 5),
            min(dates.MAX_YEAR, max(year, today.year) + 2) + 1,
        ),
        "previous": {"year": previous[0], "month": previous[1]},
        "following": {"year": following[0], "month": following[1]},
        "is_past": (year, month) < (today.year, today.month),
    }


def dataset(request, context):
    return Dataset(request.user, context["today"])


def empty_state_context(request, context):
    source = planning.previous_tracked_month(
        request.user, context["year"], context["month"]
    )
    context["copy_source"] = dates.month_label(*source) if source else None
    return context
