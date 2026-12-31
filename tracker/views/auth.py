from uuid import uuid4

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.models import User
from django.db import IntegrityError
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from ..models import UserProfile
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


@require_POST
def google_login(request):
    linking = request.POST.get("action") == "link"
    if linking != request.user.is_authenticated:
        return redirect("settings" if request.user.is_authenticated else "login")

    def fail(message):
        messages.error(request, message)
        return redirect("settings" if linking else "login")

    try:
        claims = id_token.verify_oauth2_token(
            request.POST.get("credential", ""), Request(), settings.GOOGLE_CLIENT_ID
        )
    except (ValueError, GoogleAuthError):
        return fail("Could not verify Google sign-in. Please try again.")

    sub = claims.get("sub")
    email = claims.get("email")
    if not sub or not email or claims.get("email_verified") is not True:
        return fail("Please use a verified Google account.")
    picture = claims.get("picture") or ""
    if not picture.startswith("https://") or len(picture) > 2048:
        picture = ""

    try:
        with transaction.atomic():
            if linking:
                profile = UserProfile.objects.select_for_update().get(user=request.user)
                if profile.google_sub:
                    return fail("This profile already has a Google account.")
            else:
                profile = UserProfile.objects.select_related("user").filter(google_sub=sub).first()
                if not profile:
                    if User.objects.filter(email__iexact=email).exists():
                        return fail("Sign in with your password first, then connect Google in Settings.")
                    user = User.objects.create_user(
                        username="google_" + uuid4().hex, email=email,
                        first_name=(claims.get("given_name") or email.split("@")[0])[:150],
                        last_name=(claims.get("family_name") or "")[:150],
                    )
                    profile = planning.profile_for(user)
                if not profile.user.is_active:
                    return fail("This account is disabled.")
            profile.google_sub = sub
            profile.google_picture = picture
            profile.save(update_fields=["google_sub", "google_picture"])
    except IntegrityError:
        return fail("Could not connect Google. This Google account may already be linked.")

    if linking:
        messages.success(request, "Google account connected.")
        return redirect("settings")
    login(request, profile.user)
    target = request.POST.get("next")
    if url_has_allowed_host_and_scheme(target, {request.get_host()}, require_https=request.is_secure()):
        return redirect(target)
    return redirect("dashboard")
