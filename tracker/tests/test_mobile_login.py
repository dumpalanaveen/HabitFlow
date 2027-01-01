import re
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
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


@override_settings(GOOGLE_CLIENT_ID="test-client")
@patch("tracker.views.auth.id_token.verify_oauth2_token")
class GoogleLinkTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("existing", "person@example.com", "test-password")
        self.profile = profile_for(self.user)
        self.claims = {"sub": "subject", "email": "Person@example.com", "email_verified": True}

    def test_first_link_then_direct_sign_in(self, verify):
        verify.return_value = self.claims
        response = self.client.post("/login/google/", {"credential": "mock"})
        self.assertRedirects(response, "/verify-email/")
        self.assertContains(self.client.get("/verify-email/"), "Connect Google and sign in")
        self.client.post("/verify-email/", {"code": "wrong"})
        self.profile.refresh_from_db()
        self.assertIsNone(self.profile.google_sub)
        self.assertNotIn("_auth_user_id", self.client.session)
        code = re.search(r"\b\d{6}\b", mail.outbox[0].body).group()
        self.assertRedirects(self.client.post("/verify-email/", {"code": code}), "/dashboard/")
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.google_sub, "subject")
        self.client.logout()
        self.assertRedirects(self.client.post("/login/google/", {"credential": "mock"}), "/dashboard/")
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(User.objects.count(), 1)

    def test_cannot_replace_linked_account(self, verify):
        verify.return_value = self.claims
        self.profile.google_sub = "different"
        self.profile.save()
        self.assertRedirects(self.client.post("/login/google/", {"credential": "mock"}), "/login/")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertFalse(mail.outbox)
