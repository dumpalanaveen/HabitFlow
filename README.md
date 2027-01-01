
## First sign-in email verification

New password accounts and existing unverified accounts must enter a six-digit
code once. Changing the address requires verification at the next password
sign-in. Google authentication continues through Google.

Verification uses the Brevo HTTPS API locally and on Render. Set both values
in your private local .env and in Render's web service environment.

```dotenv
BREVO_API_KEY=
DEFAULT_FROM_EMAIL=
```

Use a Brevo API key and a sender verified in Brevo. Restart Django locally
and redeploy on Render. Check Brevo transactional logs for delivery status.

Run python manage.py migrate before starting the updated app.

Set DJANGO_SECRET_KEY to a stable, randomly generated secret in each environment.
Configure GOOGLE_CLIENT_ID for Google sign-in and GOOGLE_SITE_VERIFICATION for
site ownership verification. Both Google identifiers appear in public HTML.
Keep the Brevo API key and Django secret private. Never commit .env.
