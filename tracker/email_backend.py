import logging
from email.utils import parseaddr

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)


class BrevoBackend(BaseEmailBackend):
    """Deliver plain-text verification messages over HTTPS."""

    def send_messages(self, email_messages):
        sent = 0
        for message in email_messages:
            if not message.to:
                continue
            try:
                if not settings.BREVO_API_KEY or not message.from_email:
                    raise OSError("Set BREVO_API_KEY and DEFAULT_FROM_EMAIL")
                response = requests.post(
                    "https://api.brevo.com/v3/smtp/email",
                    headers={"api-key": settings.BREVO_API_KEY},
                    json={
                        "sender": {"name": "HabitFlow", "email": parseaddr(message.from_email)[1]},
                        "to": [{"email": address} for address in message.to],
                        "subject": message.subject,
                        "textContent": message.body,
                    },
                    timeout=settings.EMAIL_TIMEOUT,
                    allow_redirects=False,
                )
                if response.status_code != 201:
                    raise OSError(f"Brevo returned HTTP {response.status_code}")
            except OSError as error:
                logger.error("Brevo delivery failed (%s)", error if type(error) is OSError else type(error).__name__)
                if not self.fail_silently:
                    raise
            else:
                sent += 1
        return sent
