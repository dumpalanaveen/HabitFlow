import secrets
from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.views import LoginView
from django.core.mail import send_mail
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters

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

from ..forms import AccountEmailForm, EmailLoginForm, RegisterForm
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
        return begin_verification(request, user)
    return render(request, "registration/register.html", {"form": form})


@require_POST
def google_login(request):
    linking = request.POST.get("action") == "link"
    if linking != request.user.is_authenticated:
        return redirect("settings" if request.user.is_authenticated else "login")

    def fail(message):
        messages.error(request, message)
        return redirect("settings" if linking else "login")

    if not settings.GOOGLE_CLIENT_ID:
        return fail("Google sign-in is unavailable.")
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
                    matches = list(User.objects.filter(email__iexact=email)[:2])
                    if matches:
                        if len(matches) != 1 or not matches[0].is_active:
                            return fail("Use your username and password to sign in.")
                        existing = planning.profile_for(matches[0])
                        if existing.google_sub:
                            return fail("Use the Google account already connected to this profile.")
                        return begin_verification(
                            request, matches[0], google={"sub": sub, "picture": picture}
                        )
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


class PasswordLogin(LoginView):
    authentication_form = EmailLoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        user = form.get_user()
        if planning.profile_for(user).verified_email != (user.email.lower() or "") or not user.email:
            return begin_verification(self.request, user, self.get_success_url())
        return super().form_valid(form)


def begin_verification(request, user, destination="dashboard", *, google=None):
    request.session.cycle_key()
    request.session["verification"] = {
        "id": user.pk, "email": user.email, "auth": user.get_session_auth_hash(),
        "destination": destination, "started": timezone.now().timestamp(),
        "google": google, "challenge": secrets.token_hex(16),
    }
    if user.email:
        send_code(request, user)
    return redirect("verify_email")


def code_value(request, user, code):
    challenge = request.session["verification"]["challenge"]
    return f"{challenge}:{user.email}:{code}"


def send_code(request, user):
    code = f"{secrets.randbelow(1000000):06d}"
    now = timezone.now()
    with transaction.atomic():
        profile = UserProfile.objects.select_for_update().get(user=user)
        if profile.verification_sent and now - profile.verification_sent < timedelta(minutes=1):
            messages.error(request, "Wait one minute, then select Resend code on this page.")
            return
        profile.verification_hash = make_password(code_value(request, user, code))
        profile.verification_sent = now
        profile.verification_attempts = 0
        profile.save(update_fields=["verification_hash", "verification_sent", "verification_attempts"])
    try:
        subject = ("Connect Google to your HabitFlow account"
                   if request.session["verification"]["google"] else "Verify your HabitFlow email")
        delivered = send_mail(
            subject,
            f"Your HabitFlow verification code is {code}. It expires in 10 minutes. "
            "If you did not request this, ignore this email.",
            settings.DEFAULT_FROM_EMAIL, [user.email],
        )
    except OSError:
        delivered = False
    if not delivered:
        UserProfile.objects.filter(pk=profile.pk, verification_hash=profile.verification_hash).update(
            verification_hash="", verification_sent=None)
        messages.error(request, "Email delivery failed. Please try again later.")


@sensitive_post_parameters("code")
def verify_email(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    pending = request.session.get("verification")
    if not pending or not pending.get("challenge") or timezone.now().timestamp() - pending["started"] > 1800:
        return redirect("login")
    user = User.objects.filter(pk=pending["id"], is_active=True, email=pending["email"]).first()
    if not user or user.get_session_auth_hash() != pending["auth"]:
        return redirect("login")

    google = pending.get("google")
    context = {"email": user.email, "connecting_google": bool(google)}
    if not user.email or User.objects.filter(email__iexact=user.email).exclude(pk=user.pk).exists():
        if google:
            return redirect("login")
        form = AccountEmailForm(request.POST or None, instance=user)
        if request.method == "POST" and form.is_valid():
            form.save()
            return begin_verification(request, user, pending["destination"])
        context["email_form"] = form
    elif request.method == "POST":
        if request.POST.get("action") == "resend":
            send_code(request, user)
            return redirect("verify_email")
        code = request.POST.get("code", "").strip()
        with transaction.atomic():
            profile = UserProfile.objects.select_for_update().get(user=user)
            if (not profile.verification_hash or profile.verification_attempts >= 5 or
                    timezone.now() - profile.verification_sent >= timedelta(minutes=10)):
                context["error"] = "Request a new code to continue."
            elif len(code) != 6 or not check_password(code_value(request, user, code), profile.verification_hash):
                profile.verification_attempts += 1
                profile.save(update_fields=["verification_attempts"])
                context["error"] = "Incorrect code. Please try again."
            else:
                profile.verified_email = user.email.lower()
                profile.verification_hash = ""
                profile.verification_sent = None
                fields = ["verified_email", "verification_hash", "verification_sent"]
                if google:
                    if profile.google_sub:
                        messages.error(request, "This profile already has a Google account. Sign in again.")
                        return redirect("login")
                    profile.google_sub = google["sub"]
                    profile.google_picture = google["picture"]
                    fields.extend(["google_sub", "google_picture"])
                try:
                    with transaction.atomic():
                        profile.save(update_fields=fields)
                except IntegrityError:
                    messages.error(request, "Account details changed. Please sign in again.")
                    return redirect("login")
                del request.session["verification"]
                login(request, user)
                return redirect(pending["destination"])
    return render(request, "registration/verify_email.html", context)
