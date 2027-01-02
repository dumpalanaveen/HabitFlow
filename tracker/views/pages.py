"""Read-mostly pages: dashboard, tracker, analytics, history, settings."""
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import redirect, render

from ..forms import PreferencesForm, ProfileForm
from ..context_processors import in_android
from ..services import analytics, planning
from ..services.dates import month_dates, today_for, week_periods
from .common import context_for, dataset, empty_state_context
from .android import available as android_available
from .workouts import workout_chart


def home(request):
    if in_android(request) and not request.user.is_authenticated:
        return redirect("login")
    if not request.user.is_authenticated:
        return render(request, "tracker/landing.html", {"android_available": android_available()})
    return redirect("dashboard")


@login_required
def dashboard(request):
    context = context_for(request)
    if in_android(request):
        context["workout_chart"] = workout_chart(request.user, context["today"])
    data = dataset(request, context)
    context["payload"] = analytics.payload(
        data, context["profile"], context["year"], context["month"]
    )
    context["has_activities"] = bool(data.by_month[(context["year"], context["month"])])
    return render(request, "tracker/dashboard.html",
                  empty_state_context(request, context))


def build_grid(data, year, month):
    """Table structure for the tracking sheet, grouped by week."""
    today = data.today
    weeks = [
        {"number": n, "days": [d for d in month_dates(year, month) if a <= d <= b]}
        for n, a, b in week_periods(year, month)
    ]
    rows = []
    for entry in data.by_month[(year, month)]:
        cells = []
        for week in weeks:
            for day in week["days"]:
                if not entry.is_scheduled(day):
                    state = "off"
                elif day > today:
                    state = "future"
                elif data.is_done(entry, day):
                    state = "done"
                else:
                    state = "open" if day == today else "missed"
                cells.append({
                    "date": day, "state": state, "week": week["number"],
                    "is_today": day == today,
                })
        rows.append({"entry": entry, "cells": cells})
    return weeks, rows


@login_required
def monthly_tracker(request):
    if in_android(request):
        return redirect("dashboard")
    context = context_for(request)
    data = dataset(request, context)
    year, month = context["year"], context["month"]
    context["weeks"], context["rows"] = build_grid(data, year, month)
    context["payload"] = analytics.payload(data, context["profile"], year, month)
    context["weekly_tasks"] = analytics.weekly_tasks(data, year, month)
    return render(request, "tracker/tracker.html",
                  empty_state_context(request, context))


@login_required
def analytics_page(request):
    context = context_for(request)
    data = dataset(request, context)
    context["payload"] = analytics.payload(
        data, context["profile"], context["year"], context["month"]
    )
    return render(request, "tracker/analytics.html", context)


def parse_month_key(value, available):
    return next((m for m in available if f"{m['year']}-{m['month']:02d}" == value), None)


@login_required
def history_page(request):
    context = context_for(request)
    data = dataset(request, context)
    months = analytics.history(data, context["profile"])
    for item in months:
        item["key"] = f"{item['year']}-{item['month']:02d}"

    first = parse_month_key(request.GET.get("a"), months)
    second = parse_month_key(request.GET.get("b"), months)
    if not (first and second) and len(months) >= 2:
        first, second = months[-2], months[-1]
    comparison = None
    if first and second:
        sides = [
            {r["activity_id"]: r for r in
             analytics.activity_rows(data, m["year"], m["month"])}
            for m in (first, second)
        ]
        activities = []
        for key in sorted(set(sides[0]) | set(sides[1])):
            a, b = sides[0].get(key), sides[1].get(key)
            change = None
            if a and b and None not in (a["percentage"], b["percentage"]):
                change = round(b["percentage"] - a["percentage"], 1)
            activities.append({"name": (b or a)["name"], "a": a, "b": b,
                               "change": change})
        change = None
        if None not in (first["percentage"], second["percentage"]):
            change = round(second["percentage"] - first["percentage"], 1)
        comparison = {"a": first, "b": second, "activities": activities,
                      "change": change}

    context.update(months=list(reversed(months)), comparison=comparison,
                   payload={"history": months})
    return render(request, "tracker/history.html", context)


@login_required
def settings_page(request):
    profile = planning.profile_for(request.user)
    action = request.POST.get("action")
    profile_form = ProfileForm(
        request.POST if action == "profile" else None, instance=request.user)
    preferences_form = PreferencesForm(
        request.POST if action == "preferences" else None, instance=profile)
    password_form = PasswordChangeForm(
        request.user, request.POST if action == "password" else None)
    password_form.fields["new_password1"].help_text = ""
    password_form.fields["old_password"].widget.attrs.pop("autofocus", None)
    forms = {"profile": profile_form, "preferences": preferences_form,
             "password": password_form}
    if request.method == "POST" and action in forms and forms[action].is_valid():
        saved = forms[action].save()
        if action == "profile" and "email" in profile_form.changed_data:
            profile.verified_email = None
            profile.save(update_fields=["verified_email"])
        if action == "password":
            update_session_auth_hash(request, saved)
        messages.success(request, "Settings saved.")
        return redirect("settings")
    return render(request, "tracker/settings.html", {
        "android_available": android_available(),
        "today": today_for(profile),
        "profile_form": profile_form,
        "preferences_form": preferences_form,
        "password_form": password_form,
    })

