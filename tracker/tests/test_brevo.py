from unittest.mock import patch

import requests
from django.core.mail import send_mail
from django.test import SimpleTestCase, override_settings


@override_settings(EMAIL_BACKEND="tracker.email_backend.BrevoBackend", BREVO_API_KEY="test")
@patch("tracker.email_backend.requests.post")
class BrevoTests(SimpleTestCase):
    def send_code(self):
        return send_mail("Verify", "Code 123456", "sender@example.com", ["user@example.com"])

    def test_accepted(self, post):
        post.return_value.status_code = 201
        self.assertEqual(self.send_code(), 1)
        args = post.call_args.kwargs
        self.assertEqual(args["headers"]["api-key"], "test")
        self.assertEqual(args["json"]["sender"], {
            "name": "HabitFlow", "email": "sender@example.com",
        })
        self.assertEqual(args["json"]["textContent"], "Code 123456")
        self.assertEqual(args["json"]["to"], [{"email": "user@example.com"}])

    def test_failure_reaches_auth_error_handler(self, post):
        post.return_value.status_code = 401
        with self.assertLogs("tracker.email_backend"), self.assertRaises(OSError):
            self.send_code()
        post.side_effect = requests.Timeout()
        with self.assertLogs("tracker.email_backend"), self.assertRaises(OSError):
            self.send_code()

    @override_settings(BREVO_API_KEY="")
    def test_missing_key_skips_network(self, post):
        with self.assertLogs("tracker.email_backend"), self.assertRaises(OSError):
            self.send_code()
        post.assert_not_called()
