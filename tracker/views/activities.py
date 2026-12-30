"""Activity management and weekly task definitions."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from ..forms import ActivityForm, WeeklyTaskForm
from ..models import Activity, MonthlyActivity, WeeklyActivity
from ..services import planning
from ..services.dates import month_bounds
from .common import context_for, empty_state_context


def back(request, fallback="manage"):
    target = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(target, {request.get_host()}):
        return redirect(target)
    return redirect(fallback)


@login_required
def manage(request):
    context = context_for(request)
    entries = MonthlyActivity.objects.filter(
        user=request.user, year=context["year"], month=context["month"]
    ).select_related("activity")
    last = month_bounds(context["year"], context["month"])[1]
    scheduled_ids = {e.activity_id for e in entries}
    context.update(
        entries=[{"entry": e, "ended": e.end_date < last} for e in entries],
        is_current=(context["year"], context["month"]) == (
            context["today"].year, context["today"].month),
        running=planning.running_count(request.user, context["year"], context["month"]),
        unscheduled=Activity.objects.filter(
            user=request.user, is_active=True).exclude(id__in=scheduled_ids),
        archived=Activity.objects.filter(user=request.user, is_active=False),
    )
    return render(request, "tracker/manage.html",
                  empty_state_context(request, context))


@login_required
def activity_form(request, year, month, activity_id=None, replace_id=None):
    """Add, edit, or replace an activity for one month."""
    context = context_for(request, year, month)
    year, month = context["year"], context["month"]
    today = context["today"]
    owned = Activity.objects.filter(user=request.user)
    activity = get_object_or_404(owned, pk=activity_id) if activity_id else None
    replaced = get_object_or_404(
        owned, pk=replace_id, is_active=True) if replace_id else None
    if replaced and (year, month) != (today.year, today.month):
        messages.error(request, "Activities can only be replaced in the current month.")
        return redirect(f"{reverse('manage')}?year={year}&month={month}")
    if context["is_past"] and (activity or replaced):
        messages.error(request, "Past months are kept as a record and cannot be edited.")
        return redirect(f"{reverse('manage')}?year={year}&month={month}")

    first, last = month_bounds(year, month)
    entry = activity and activity.months.filter(year=year, month=month).first()
    start = entry.start_date if entry else (
        planning.default_start(year, month, today) or first)
    initial = {
        "start_date": start.isoformat(),
        "target_days": entry.target_days if entry else (last - start).days + 1,
    }
    form = ActivityForm(request.POST or None, instance=activity, initial=initial,
                        year=year, month=month)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                if replaced:
                    planning.archive(replaced, today)
                # is_valid() already copied values onto the instance, so reload it.
                fresh = activity and owned.get(pk=activity.pk)
                planning.save_activity(
                    request.user, form.cleaned_data, year, month, today, fresh)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Activity saved.")
            return redirect(f"{reverse('manage')}?year={year}&month={month}")
    context.update(form=form, activity=activity, replaced=replaced)
    return render(request, "tracker/activity_form.html", context)


@login_required
@require_POST
def activity_action(request, activity_id, action):
    activity = get_object_or_404(Activity, pk=activity_id, user=request.user)
    context = context_for(request, request.POST.get("year"), request.POST.get("month"))
    try:
        if action == "archive":
            planning.archive(activity, context["today"])
            messages.success(request, "Activity archived. Its history is kept.")
        elif action == "restore":
            planning.restore(activity, context["today"])
            messages.success(request, "Activity restored.")
        elif action == "schedule" and activity.is_active:
            year, month = context["year"], context["month"]
            planning.check_limit(request.user, year, month)
            planning.schedule(activity, year, month,
                              planning.default_start(year, month, context["today"]))
            messages.success(request, "Activity added to the month.")
        else:
            messages.error(request, "That action is not available.")
    except ValidationError as error:
        messages.error(request, error.messages[0])
    return back(request)


@login_required
@require_POST
def month_setup(request):
    context = context_for(request, request.POST.get("year"), request.POST.get("month"))
    year, month = context["year"], context["month"]
    if request.POST.get("mode") == "copy":
        added = planning.copy_previous(request.user, year, month)
        messages.success(request, f"Copied {added} activities.")
    elif request.POST.get("mode") == "defaults":
        planning.create_defaults(request.user, year, month, context["today"])
        messages.success(request, "Added the example activities.")
    return back(request)


@login_required
@require_POST
def weekly_task_add(request):
    context = context_for(request, request.POST.get("year"), request.POST.get("month"))
    form = WeeklyTaskForm(request.POST)
    if form.is_valid():
        _, created = WeeklyActivity.objects.get_or_create(
            user=request.user, name=form.cleaned_data["name"],
            year=context["year"], month=context["month"])
        if created:
            messages.success(request, "Weekly task added.")
        else:
            messages.error(request, "That weekly task already exists.")
    else:
        messages.error(request, "Enter a task name of up to 100 characters.")
    return back(request, "tracker")


@login_required
@require_POST
def weekly_task_delete(request, task_id):
    get_object_or_404(WeeklyActivity, pk=task_id, user=request.user).delete()
    messages.success(request, "Weekly task deleted.")
    return back(request, "tracker")
