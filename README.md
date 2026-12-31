
## First sign-in email verification

New password accounts and existing unverified accounts must enter a six-digit
code once. Changing the address requires verification at the next password
sign-in. Google authentication continues through Google.

For local development with DEBUG enabled and no EMAIL_HOST, open the newest
file in .local-mail to read the code. Keep this directory private.

To deliver real mail, configure these values in the untracked .env file
or deployment environment and restart Django. Replace all sample values.

```dotenv
EMAIL_HOST=smtp.example.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=sender@example.com
EMAIL_HOST_PASSWORD=replace-with-provider-credential
DEFAULT_FROM_EMAIL=sender@example.com
```

Run python manage.py migrate before starting the updated app.

Set DJANGO_SECRET_KEY to a stable, randomly generated secret in each environment.
Configure GOOGLE_CLIENT_ID for Google sign-in and GOOGLE_SITE_VERIFICATION for
site ownership verification. Both Google identifiers appear in public HTML.
Keep the SMTP password and Django secret private. Never commit .env.
