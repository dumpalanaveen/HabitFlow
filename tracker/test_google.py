from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.test import TestCase, override_settings


@override_settings(GOOGLE_CLIENT_ID="test-client-id")
class GoogleLoginTests(TestCase):
    def setUp(self):
        self.claims = dict(sub="123", email="test@example.org", email_verified=True,
                           picture="https://lh3.googleusercontent.com/photo")
        verifier = patch("tracker.views.auth.id_token.verify_oauth2_token",
                         return_value=self.claims)
        self.verify = verifier.start()
        self.addCleanup(verifier.stop)

    def test_signup_and_return(self):
        for path in ("/login/", "/register/"):
            self.assertContains(self.client.get(path), settings.GOOGLE_CLIENT_ID)
        response = self.client.post("/login/google/", {"credential": "token"})
        self.assertRedirects(response, "/dashboard/", fetch_redirect_response=False)
        self.assertFalse(User.objects.get().has_usable_password())
        self.assertContains(self.client.get("/settings/"), self.claims["picture"])
        self.client.logout()
        self.claims["email"] = "new@example.org"
        self.client.post("/login/google/", {"credential": "token"})
        self.assertEqual(User.objects.count(), 1)
        self.assertIn("_auth_user_id", self.client.session)

    def test_existing_account_requires_link(self):
        user = User.objects.create_user("local", self.claims["email"])
        self.client.post("/login/google/", {"credential": "token"})
        self.assertNotIn("_auth_user_id", self.client.session)
        self.client.force_login(user)
        self.client.get("/settings/")
        self.client.post("/login/google/", {"credential": "token", "action": "link"})
        self.assertEqual(user.profile.google_sub, "123")

    def test_invalid_token(self):
        self.verify.side_effect = ValueError
        self.client.post("/login/google/", {"credential": "invalid"})
        self.assertFalse(User.objects.exists())

