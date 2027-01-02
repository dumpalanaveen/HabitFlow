from django.conf import settings

from .services.planning import profile_for


def in_android(request):
    return " HabitFlowAndroid/" in request.headers.get("User-Agent", "")


def preferences(request):
    profile = profile_for(request.user) if request.user.is_authenticated else None
    return {
        "in_android": in_android(request),
        "theme": profile.theme if profile else "light",
        "account_profile": profile,
        "google_site_verification": settings.GOOGLE_SITE_VERIFICATION,
        "google_client_id": settings.GOOGLE_CLIENT_ID,
    }
