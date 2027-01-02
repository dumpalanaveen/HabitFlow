from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client

from tracker.models import HealthDay
from .base import TrackerTestCase


class HealthSyncTests(TrackerTestCase):
    def setUp(self):
        super().setUp()
        self.app = {"HTTP_USER_AGENT": "Android wv HabitFlowAndroid/1.2.0 HealthSync/1"}
        self.page = self.client.get("/workouts/", **self.app)
        self.key = self.page.context["sync_key"]

    def sync(self, **values):
        return self.client.post("/workouts/sync/", {"sync_key": self.key, **values})

    def test_availability(self):
        self.assertContains(self.page, "Sync today")
        self.assertNotContains(self.client.get("/workouts/"), "Sync today")
        self.assertNotContains(self.client.get("/workouts/", HTTP_USER_AGENT="Android HabitFlowAndroid/1.2.0"), "Sync today")
        self.assertEqual(self.client.get("/workouts/sync/").status_code, 405)
        self.assertEqual(Client().post("/workouts/sync/").status_code, 302)

    def test_noise_sync_and_workout_cards(self):
        self.assertNotContains(self.page, "Sync NoiseFit")
        self.assertContains(self.page, "No sync today")
        self.sync(steps=0, minutes=18)
        page = self.client.get("/workouts/", HTTP_USER_AGENT="Android HabitFlowAndroid/1.6.0 NoiseFitSync/1 HealthSync/1")
        self.assertContains(page, "/android/health/?source=noise&amp;date=")
        self.assertContains(page, "<strong>0</strong>")
        self.assertContains(page, "18 min synced")
        self.assertNotContains(page, "No sync today")

    def test_replace_and_partial(self):
        self.assertRedirects(self.sync(steps=4500, minutes=25), "/workouts/")
        self.sync(steps=6700, minutes="")
        self.sync(steps=6700)
        day = HealthDay.objects.get()
        self.assertEqual((day.steps, day.minutes, day.user), (6700, 25, self.user))
        web = self.client.get("/workouts/")
        self.assertContains(web, "6700 steps")
        self.assertContains(web, "25 min")
        self.assertEqual(web.context["minutes"], 0)
        self.sync(minutes=0)
        self.assertEqual(HealthDay.objects.get().minutes, 0)

    def test_reject_bad_or_stale_values(self):
        for fields in ({}, {"minutes": -1}, {"steps": "abc", "minutes": 1}, {"minutes": 1600},
                       {"sync_key": "invalid", "steps": 5}):
            self.sync(**fields)
        self.today += timedelta(days=1)
        self.sync(steps=500)
        self.assertFalse(HealthDay.objects.exists())

    def test_isolation_and_removal(self):
        self.sync(steps=1234)
        other = Client()
        other.force_login(User.objects.create_user("elsewhere"))
        other.post("/workouts/sync/", {"sync_key": self.key, "steps": 200})
        self.assertNotContains(other.get("/workouts/"), "1234 steps")
        other.post("/workouts/clear-health/")
        self.assertEqual(HealthDay.objects.get().steps, 1234)
        self.client.post("/workouts/clear-health/")
        self.assertFalse(HealthDay.objects.exists())
