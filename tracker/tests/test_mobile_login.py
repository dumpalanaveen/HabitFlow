from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

from tracker.services.planning import profile_for


@override_settings(GOOGLE_CLIENT_ID="test-client", SESSION_COOKIE_SECURE=True,
                   CSRF_COOKIE_SECURE=True, ALLOWED_HOSTS=["habitflow-akjj.onrender.com"])
class MobileSignInTests(TestCase):
    def setUp(self):
        host = "habitflow-akjj.onrender.com"
        self.browser = Client(enforce_csrf_checks=True, HTTP_HOST=host,
                              HTTP_USER_AGENT="Mozilla/5.0 (Linux; Android 15) Chrome/131 Mobile")
        page = self.browser.get("/login/", secure=True)
        self.assertEqual(page.status_code, 200)
        self.token = str(page.context["csrf_token"])
        self.origin = "https://" + host

    def sign_in(self, path, **fields):
        response = self.browser.post(
            path, {"csrfmiddlewaretoken": self.token, **fields}, secure=True,
            HTTP_ORIGIN=self.origin, HTTP_REFERER=self.origin + "/login/",
        )
        self.assertRedirects(response, "/dashboard/", fetch_redirect_response=False)
        self.assertContains(self.browser.get("/dashboard/", secure=True), "phone-summary")

    def test_verified_password(self):
        user = User.objects.create_user("mobile", "mobile@example.com", "test-only-password")
        profile = profile_for(user)
        profile.verified_email = user.email
        profile.save()
        self.sign_in("/login/", username=user.email, password="test-only-password")

    @patch("tracker.views.auth.id_token.verify_oauth2_token")
    def test_google_callback_and_session(self, verify):
        verify.return_value = {"sub": "mobile-user", "email": "mobile@example.com",
                               "email_verified": True}
        self.sign_in("/login/google/", credential="test-token", action="login", next="")
        verify.assert_called_once()
