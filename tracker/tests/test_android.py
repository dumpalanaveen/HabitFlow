from django.test import SimpleTestCase, override_settings


@override_settings(ANDROID_APK_URL="", ANDROID_CERT_SHA256="")
class AndroidDistributionTests(SimpleTestCase):
    def test_unconfigured(self):
        self.assertNotContains(self.client.get("/"), "Download Android APK")
        self.assertEqual(self.client.get("/download/android/").status_code, 404)
        self.assertEqual(self.client.get("/.well-known/assetlinks.json").json(), [])

    @override_settings(ANDROID_CERT_SHA256="ab" * 32,
                       ANDROID_APK_URL="https://example.org/HabitFlow.apk")
    def test_release(self):
        self.assertContains(self.client.get("/"), "Download Android APK")
        self.assertRedirects(self.client.get("/download/android/?url=https://other.example"),
                             "https://example.org/HabitFlow.apk", fetch_redirect_response=False)
        target = self.client.get("/.well-known/assetlinks.json").json()[0]["target"]
        self.assertEqual(target["package_name"], "com.habitflow.tracker")
        self.assertEqual(target["sha256_cert_fingerprints"], [":".join(["AB"] * 32)])

    @override_settings(ANDROID_CERT_SHA256="ab" * 32)
    def test_invalid_config(self):
        for url in ("http://example.org/app.apk", "https://example.org/app.html"):
            with self.settings(ANDROID_APK_URL=url):
                self.assertEqual(self.client.get("/download/android/").status_code, 404)
        with self.settings(ANDROID_CERT_SHA256="invalid", ANDROID_APK_URL="https://example.org/a.apk"):
            self.assertEqual(self.client.get("/download/android/").status_code, 404)
