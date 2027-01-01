import re
from urllib.parse import urlsplit

from django.conf import settings
from django.http import Http404, JsonResponse
from django.shortcuts import redirect


def fingerprint():
    digest = settings.ANDROID_CERT_SHA256.replace(":", "").upper()
    if re.fullmatch("[A-F0-9]{64}", digest):
        return ":".join(digest[i:i+2] for i in range(0, 64, 2))


def available():
    try:
        url = urlsplit(settings.ANDROID_APK_URL)
        return bool(fingerprint() and url.scheme == "https" and url.hostname
                    and not url.username and url.path.lower().endswith(".apk"))
    except ValueError:
        return False


def download(request):
    if not available():
        raise Http404
    return redirect(settings.ANDROID_APK_URL)


def asset_links(request):
    cert = fingerprint()
    return JsonResponse([{
        "relation": ["delegate_permission/common.handle_all_urls"],
        "target": {
            "namespace": "android_app",
            "package_name": "com.habitflow.tracker",
            "sha256_cert_fingerprints": [cert],
        },
    }] if cert else [], safe=False)
