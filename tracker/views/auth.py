from django.contrib.auth import login
from django.db import transaction
from django.shortcuts import redirect, render

from ..forms import RegisterForm
from ..services import dates, planning


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            profile = planning.profile_for(user)
            if form.cleaned_data["use_examples"]:
                today = dates.today_for(profile)
                planning.create_defaults(user, today.year, today.month, today)
        login(request, user)
        return redirect("dashboard")
    return render(request, "registration/register.html", {"form": form})
