from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..context_processors import in_android
from ..models import HealthDay, Workout
from ..services import dates, planning


class WorkoutForm(forms.ModelForm):
    class Meta:
        model = Workout
        fields = ["kind", "minutes", "date"]
        labels = {"kind": "Workout", "minutes": "Duration (minutes)"}
        widgets = {"date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
                   "minutes": forms.NumberInput(attrs={"inputmode": "numeric", "placeholder": "30"})}

    def __init__(self, *args, today, **kwargs):
        super().__init__(*args, **kwargs)
        self.today = today
        self.label_suffix = ""
        self.fields["kind"].choices = [("", "Choose a workout"), *Workout.TYPES]
        self.fields["date"].initial = today
        self.fields["date"].widget.attrs["max"] = today.isoformat()

    def clean_date(self):
        day = self.cleaned_data["date"]
        if day > self.today:
            raise forms.ValidationError("Choose today or an earlier date.")
        return day


@login_required
def workouts(request):
    profile = planning.profile_for(request.user)
    today = dates.today_for(profile)
    zone = str(dates.profile_zone(profile))
    form = WorkoutForm(request.POST if request.method == "POST" else None, today=today)
    if form.is_valid():
        workout = form.save(commit=False)
        workout.user = request.user
        workout.save()
        return redirect("workouts")
    items = Workout.objects.filter(user=request.user)
    week = items.filter(date__range=(today - timedelta(days=6), today))
    can_sync = in_android(request) and " HealthSync/1" in request.headers.get("User-Agent", "")
    chart = workout_chart(request.user, today) if in_android(request) else None
    return render(request, "tracker/workouts.html", {
        "chart": chart,
        "noise_sync": can_sync and " NoiseFitSync/1" in request.headers.get("User-Agent", ""),
        "can_sync": can_sync, "zone": zone,
        "sync_key": signing.dumps([request.user.pk, today.isoformat(), zone], salt="health-day") if can_sync else "",
        "health_days": HealthDay.objects.filter(user=request.user)[:7],
        "today": today, "form": form, "items": items[:20],
        "minutes": chart["manual"] if chart else week.aggregate(total=Sum("minutes", default=0))["total"],
        "days": sum(day["manual"] > 0 for day in chart["days"]) if chart else week.order_by().values("date").distinct().count(),
    })


class HealthForm(forms.Form):
    steps = forms.IntegerField(required=False, min_value=0, max_value=1000000)
    minutes = forms.IntegerField(required=False, min_value=0, max_value=1560)


def workout_chart(user, today):
    first = today - timedelta(days=6)
    manual = dict(Workout.objects.filter(user=user, date__range=(first, today))
                  .order_by().values("date").annotate(total=Sum("minutes")).values_list("date", "total"))
    imports = {row.date: row for row in HealthDay.objects.filter(user=user, date__range=(first, today))}
    synced = {day: row.minutes for day, row in imports.items() if row.minutes is not None}
    peak = max(1, *manual.values(), *synced.values(), 0)
    days = []
    for i in range(7):
        day = first + timedelta(days=i)
        logged, imported = manual.get(day, 0), synced.get(day, 0)
        days.append({
            "date": day, "manual": logged, "synced": synced.get(day),
            "manual_height": round(100 * logged / peak),
            "synced_height": round(100 * imported / peak),
        })
    return {"days": days, "manual": sum(manual.values()), "synced": sum(synced.values()),
            "has_sync": bool(synced), "steps": imports[today].steps if today in imports else None}


@login_required
@require_POST
def sync_health(request):
    profile = planning.profile_for(request.user)
    today = dates.today_for(profile)
    try:
        key = signing.loads(request.POST.get("sync_key", ""), salt="health-day", max_age=3600)
    except signing.BadSignature:
        key = None
    if key != [request.user.pk, today.isoformat(), str(dates.profile_zone(profile))]:
        messages.error(request, "Account or date changed, or the page expired. Sync again.")
        return redirect("workouts")
    form = HealthForm(request.POST)
    values = {k: v for k, v in form.cleaned_data.items() if v is not None} if form.is_valid() else {}
    if values:
        HealthDay.objects.update_or_create(user=request.user, date=today, defaults=values)
        messages.success(request, "Health Connect totals saved.")
    else:
        messages.error(request, "Could not save these totals. Check Health Connect and try again.")
    return redirect("workouts")


@login_required
@require_POST
def clear_health(request):
    HealthDay.objects.filter(user=request.user).delete()
    messages.success(request, "Removed all imported totals from HabitFlow.")
    return redirect("workouts")


@login_required
@require_POST
def remove_workout(request, pk):
    get_object_or_404(Workout, user=request.user, pk=pk).delete()
    return redirect("workouts")
