from django.conf import settings

from .services.planning import profile_for


def preferences(request):
    profile = profile_for(request.user) if request.user.is_authenticated else None
    return {
        "theme": profile.theme if profile else "light",
        "account_profile": profile,
        "google_site_verification": settings.GOOGLE_SITE_VERIFICATION,
        "google_client_id": settings.GOOGLE_CLIENT_ID,
    }
