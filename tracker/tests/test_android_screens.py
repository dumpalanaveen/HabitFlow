from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client, override_settings

from tracker.models import Workout
from .base import TrackerTestCase


APP = {"HTTP_USER_AGENT": "Android wv HabitFlowAndroid/1.1"}


class AndroidScreens(TrackerTestCase):
    def test_compact_home(self):
        home = self.client.get("/dashboard/", **APP)
        self.assertContains(home, 'id="checklist"')
        self.assertContains(home, 'href="/workouts/"')
        for unwanted in ('href="/tracker/', "Explore HabitFlow", "Monthly completion", "chart.umd"):
            self.assertNotContains(home, unwanted)
        self.assertRedirects(self.client.get("/tracker/", **APP), "/dashboard/")
        self.assertContains(self.client.get("/dashboard/"), 'href="/tracker/"')
        self.assertEqual(self.client.get("/tracker/").status_code, 200)

    @override_settings(GOOGLE_CLIENT_ID="test.apps.googleusercontent.com")
    def test_google_picker_only_in_android(self):
        visitor = Client()
        login = visitor.get("/login/", **APP)
        self.assertContains(login, "/android/google/?client=test.apps.googleusercontent.com")
        self.assertNotContains(login, "accounts.google.com/gsi/client")
        self.assertContains(visitor.get("/login/"), "accounts.google.com/gsi/client")
        self.assertRedirects(visitor.get("/", **APP), "/login/")

    def test_workouts_shared_with_web_and_private(self):
        self.assertEqual(Client().get("/workouts/").status_code, 302)
        data = {"date": self.today, "kind": "Strength", "minutes": 25}
        self.assertRedirects(self.client.post("/workouts/", data, **APP), "/workouts/")
        item = Workout.objects.get()
        self.assertEqual(item.user, self.user)
        self.assertContains(self.client.get("/workouts/"), "25 min")
        url = f"/workouts/{item.pk}/remove/"
        self.assertEqual(self.client.get(url).status_code, 405)
        other = Client()
        other.force_login(User.objects.create_user("other"))
        self.assertNotContains(other.get("/workouts/"), "25 min")
        self.assertEqual(other.post(url).status_code, 404)
        self.assertRedirects(self.client.post(url), "/workouts/")
        self.assertFalse(Workout.objects.exists())

    def test_workout_limits(self):
        for minutes, offset in [(0, 0), (1441, 0), (30, 1)]:
            response = self.client.post("/workouts/", {
                "date": self.today + timedelta(days=offset), "kind": "Yoga", "minutes": minutes,
            })
            self.assertTrue(response.context["form"].errors)
        self.assertFalse(Workout.objects.exists())


    def test_today_charts_separate_sources(self):
        from tracker.models import HealthDay
        day = self.today - timedelta(days=6)
        for n in (12, 18):
            Workout.objects.create(user=self.user, date=day, kind="Running", minutes=n)
        Workout.objects.create(user=self.user, date=day - timedelta(days=1), kind="Yoga", minutes=55)
        HealthDay.objects.create(user=self.user, date=self.today, minutes=60, steps=5600)
        other = User.objects.create_user("separate")
        HealthDay.objects.create(user=other, date=self.today, minutes=80, steps=500)
        home = self.client.get("/dashboard/", **APP)
        chart = home.context["workout_chart"]
        self.assertEqual(len(chart["days"]), 7)
        self.assertEqual(chart["days"][0]["manual_height"], 50)
        self.assertEqual(chart["days"][-1]["synced_height"], 100)
        self.assertContains(home, "30 min logged")
        self.assertContains(home, "60 min synced")
        self.assertContains(home, "5600 steps")
        self.assertNotContains(self.client.get("/dashboard/"), 'class="workout-week"')
