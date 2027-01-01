
## First sign-in email verification

New password accounts and existing unverified accounts must enter a six-digit
code once. Changing the address requires verification at the next password
sign-in. When a Google sign-in matches one active password account with no
Google connection, HabitFlow emails a one-time code to that account. Confirming
the code in the same browser links Google. Later sign-ins use the saved Google
identity directly. An existing Google connection cannot be replaced this way.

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

## Android

The Android project launches https://habitflow-akjj.onrender.com/ using a
Trusted Web Activity. Deploy the Django changes there to see the new mobile UI
on the phone. Browser sessions handle authentication. Internet access is required.

Open android/ in Android Studio or use Gradle 8.11.1 with JDK 17 or 18,
Android SDK 36 and build tools 35.0.0. From the repository root run
`android\gradlew.bat -p android assembleDebug assembleRelease` on Windows.
The APKs are under
android/build/outputs/apk/. The debug package uses a separate .debug ID.
It opens in a browser tab until verified and is only for testing.

### Website downloads

1. In Android Studio use Generate Signed Bundle / APK, select APK and sign
   the release variant with your private release keystore. Keep the key and
   passwords backed up outside the repository. Reuse that key for updates
   and increment versionCode and versionName in android/build.gradle.
2. Run `apksigner verify --verbose --print-certs HabitFlow.apk` on the
   signed release. Copy the signer certificate SHA-256 digest into
   ANDROID_CERT_SHA256 in the Django environment. Never use the debug
   certificate or APK file hash for this setting.
3. Host the signed APK at a stable HTTPS address ending in .apk. Set
   ANDROID_APK_URL to that address. Redeploy Django. The landing page
   and Settings will link to /download/android/ once both settings are valid.
   Django redirects to the configured host. It does not verify the remote file.
4. Confirm /.well-known/assetlinks.json returns the release fingerprint over
   HTTPS without redirects. Test the signed APK on Android 8+ with a compatible
   browser. Check sign-in, habit saving, and reopening the app. Until the browser
   verifies the domain, its toolbar may appear. For another domain change both
   AndroidManifest.xml and res/values/strings.xml before rebuilding.
