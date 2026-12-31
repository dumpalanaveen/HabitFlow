import re
from datetime import date, timedelta

from django.core import mail
from django.utils import timezone

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import Client
from django.urls import reverse

from tracker.models import (
    Activity, ActivityLog, MonthlyActivity, MonthlyReflection, WeeklyActivity,
)
from tracker.services import planning

from .base import TrackerTestCase


class AuthTests(TrackerTestCase):
    def test_registration_seeds_seven_activities_from_today(self):
        client = Client()
        response = client.post(reverse("register"), {
            "username": "ravi", "email": "ravi@example.com", "password1": "Str0ng!pass-123",
            "password2": "Str0ng!pass-123", "use_examples": "on"})
        self.assertRedirects(response, reverse("verify_email"))
        self.assertNotIn("_auth_user_id", client.session)
        code = re.search(r"\b[0-9]{6}\b", mail.outbox[0].body).group()
        response = client.post(reverse("verify_email"), {"code": code})
        self.assertRedirects(response, reverse("dashboard"))
        client.logout()
        response = client.post(reverse("login"), {
            "username": "Ravi@example.com", "password": "Str0ng!pass-123"})
        self.assertRedirects(response, reverse("dashboard"))
        self.assertEqual(len(mail.outbox), 1)
        entries = MonthlyActivity.objects.filter(user__username="ravi")
        self.assertEqual(entries.count(), 7)
        self.assertEqual(entries.first().start_date, self.today)

    def test_first_login_and_expired_code(self):
        visitor = Client()
        visitor.post(reverse("login"), {
            "username": self.user.username, "password": "Str0ng!pass-123"})
        visitor.post(reverse("verify_email"), {"email": "asha@example.com"})
        code = re.search(r"\b[0-9]{6}\b", mail.outbox[0].body).group()
        visitor.post(reverse("verify_email"), {"action": "resend"})
        self.assertEqual(len(mail.outbox), 1)
        visitor.post(reverse("verify_email"), {"code": "wrong!"})
        self.assertNotIn("_auth_user_id", visitor.session)
        self.profile.verification_sent = timezone.now() - timedelta(minutes=11)
        self.profile.save(update_fields=["verification_sent"])
        visitor.post(reverse("verify_email"), {"code": code})
        self.assertNotIn("_auth_user_id", visitor.session)
        visitor.post(reverse("verify_email"), {"action": "resend"})
        self.assertEqual(len(mail.outbox), 2)

    def test_weak_password_rejected(self):
        Client().post(reverse("register"), {
            "username": "weak", "email": "weak@example.com", "password1": "123", "password2": "123"})
        self.assertFalse(User.objects.filter(username="weak").exists())

    def test_public_home(self):
        response = Client().get(reverse("home"))
        self.assertTemplateUsed(response, "tracker/landing.html")
        self.assertContains(response, reverse("register"))
        self.assertContains(response, reverse("login"))

    def test_landing_login_and_logout(self):
        self.user.email = "asha@example.com"
        self.user.save()
        self.profile.verified_email = self.user.email
        self.profile.save()
        visitor = Client()
        response = visitor.post(reverse("login"), {
            "username": self.user.username, "password": "Str0ng!pass-123"})
        self.assertRedirects(response, reverse("dashboard"))
        self.assertRedirects(visitor.get(reverse("home")), reverse("dashboard"))
        self.assertRedirects(visitor.post(reverse("logout")), reverse("home"))

    def test_pages_require_login(self):
        for name in ("dashboard", "tracker", "manage", "analytics", "report",
                     "history", "settings"):
            response = Client().get(reverse(name))
            self.assertEqual(response.status_code, 302, name)
        self.assertEqual(Client().post(reverse("api_toggle")).status_code, 401)

    def test_csrf_is_enforced(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.post(reverse("api_toggle"), "{}",
                               content_type="application/json")
        self.assertEqual(response.status_code, 403)


class TrackingTests(TrackerTestCase):
    def test_midnight_rollover_into_february(self):
        self.profile.timezone = "Asia/Kolkata"
        self.profile.save()
        self.today = date(2026, 1, 31)
        january = self.make(month=1)
        self.tick(january, 31)
        response = self.client.get(reverse("tracker"))
        self.assertContains(response, 'data-midnight="1769884200000"')
        self.assertContains(response, 'data-follow-current="yes"')
        self.today = date(2026, 2, 1)
        for page in ("tracker", "dashboard"):
            self.client.get(reverse(page))
        february = MonthlyActivity.objects.get(month=2)
        self.assertEqual(february.target_days, 28)
        self.assertEqual(february.activity_id, january.activity_id)
        self.assertFalse(ActivityLog.objects.filter(monthly_activity=february).exists())
        past = self.client.get(reverse("tracker"), {"year": 2026, "month": 1})
        self.assertContains(past, 'data-follow-current="no"')

    def test_carry_forward_can_be_disabled(self):
        self.profile.auto_carry_forward = False
        self.profile.save()
        self.make(month=2)
        self.client.get(reverse("tracker"))
        self.assertFalse(MonthlyActivity.objects.filter(month=3).exists())

    def test_dashboard_feature_guide(self):
        dashboard = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard, "Explore HabitFlow")
        self.assertContains(dashboard, "Back to top")
        analytics = self.client.get(reverse("analytics"))
        for title in ("Daily productivity", "Activity progress"):
            self.assertNotContains(dashboard, title)
            self.assertContains(analytics, title)

    def toggle(self, entry, day, completed=True):
        return self.post_json("api_toggle", {
            "entry_id": entry.id, "date": day, "completed": completed})

    def test_mark_unmark_and_persist(self):
        entry = self.make()
        response = self.toggle(entry, "2026-03-17")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["today"]["percentage"], 100.0)
        page = self.client.get(reverse("tracker"))
        self.assertContains(page, 'class="cell done"')
        self.assertEqual(self.toggle(entry, "2026-03-17", False).json()["state"], "open")
        self.assertFalse(ActivityLog.objects.get().is_completed)
        self.assertEqual(self.toggle(entry, "2026-03-16", False).json()["state"], "missed")

    def test_repeat_ticks_never_duplicate(self):
        entry = self.make()
        self.toggle(entry, "2026-03-01")
        self.toggle(entry, "2026-03-01")
        self.assertEqual(ActivityLog.objects.count(), 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ActivityLog.objects.create(monthly_activity=entry, date=date(2026, 3, 1))

    def test_future_unscheduled_and_bad_input_rejected(self):
        entry = self.make(start=date(2026, 3, 10))
        for day in ("2026-03-18", "2026-03-09", "2026-04-01", "nonsense"):
            self.assertEqual(self.toggle(entry, day).status_code, 400, day)
        bad = self.post_json("api_toggle", {
            "entry_id": "1", "date": "2026-03-10", "completed": "yes"})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(ActivityLog.objects.count(), 0)

    def test_cannot_touch_another_users_data(self):
        other = User.objects.create_user("other", password="x")
        theirs = self.make("Secret", user=other)
        task = WeeklyActivity.objects.create(user=other, name="T", month=3, year=2026)
        self.assertEqual(self.toggle(theirs, "2026-03-01").status_code, 404)
        self.assertEqual(self.post_json("api_weekly", {
            "task_id": task.id, "week": 1, "completed": True}).status_code, 404)
        self.assertEqual(self.client.post(reverse(
            "activity_action", args=[theirs.activity_id, "archive"])).status_code, 404)
        self.assertEqual(self.client.get(reverse(
            "activity_edit", args=[theirs.activity_id, 2026, 3])).status_code, 404)
        self.assertEqual(self.client.post(
            reverse("weekly_delete", args=[task.id])).status_code, 404)
        for name in ("tracker", "dashboard", "report", "history"):
            self.assertNotContains(self.client.get(reverse(name)), "Secret")

    def test_weekly_tasks(self):
        task = WeeklyActivity.objects.create(
            user=self.user, name="Review", month=3, year=2026)

        def tick(week):
            return self.post_json("api_weekly", {
                "task_id": task.id, "week": week, "completed": True}).status_code

        self.assertEqual(tick(3), 200)   # week in progress
        self.assertEqual(tick(4), 400)   # future
        self.assertEqual(tick(6), 400)

    def test_month_navigation(self):
        for query in ("?year=2028&month=2", "?year=2025&month=12"):
            for name in ("dashboard", "tracker", "analytics", "report", "manage"):
                self.assertEqual(
                    self.client.get(reverse(name) + query).status_code, 200)
        self.assertEqual(
            self.client.get(reverse("tracker") + "?month=13").status_code, 404)
        self.make(year=2028, month=2)
        page = self.client.get(reverse("tracker") + "?year=2028&month=2")
        self.assertContains(page, 'data-date="2028-02-29"')


class ActivityManagementTests(TrackerTestCase):
    def form(self, **changes):
        return {"name": "Walk", "description": "", "category": "Health",
                "colour": "#10b981", "target_days": 10,
                "start_date": "2026-03-17", **changes}

    def test_create_and_edit_preserves_history(self):
        self.client.post(reverse("activity_add", args=[2026, 3]), self.form())
        activity = Activity.objects.get()
        planning.schedule(activity, 2026, 2)
        response = self.client.post(
            reverse("activity_edit", args=[activity.id, 2026, 3]),
            self.form(name="Run", target_days=12))
        self.assertEqual(response.status_code, 302)
        names = {e.month: e.activity_name_snapshot
                 for e in MonthlyActivity.objects.all()}
        self.assertEqual(names, {2: "Walk", 3: "Run"})
        self.assertEqual(MonthlyActivity.objects.get(month=3).target_days, 12)

    def test_invalid_target_and_limit(self):
        url = reverse("activity_add", args=[2026, 3])
        self.client.post(url, self.form(target_days=20))  # only 15 days left
        self.assertEqual(Activity.objects.count(), 0)
        self.profile.activity_limit = 1
        self.profile.save()
        self.client.post(url, self.form())
        self.client.post(url, self.form(name="Second"))
        self.assertEqual(Activity.objects.count(), 1)

    def test_archive_keeps_records(self):
        entry = self.make()
        self.tick(entry, 1, 2)
        self.client.post(reverse(
            "activity_action", args=[entry.activity_id, "archive"]))
        entry.refresh_from_db()
        self.assertEqual(entry.end_date, date(2026, 3, 16))
        self.assertEqual(entry.logs.count(), 2)
        self.assertFalse(entry.activity.is_active)

    def test_replace(self):
        entry = self.make("Old")
        self.client.post(
            reverse("activity_replace", args=[entry.activity_id, 2026, 3]),
            self.form(name="New"))
        self.assertFalse(Activity.objects.get(name="Old").is_active)
        self.assertTrue(MonthlyActivity.objects.filter(
            activity_name_snapshot="New").exists())

    def test_replace_is_limited_to_the_current_month(self):
        entry = self.make()
        self.client.post(
            reverse("activity_replace", args=[entry.activity_id, 2026, 4]),
            self.form(name="New", start_date="2026-04-01"))
        self.assertTrue(Activity.objects.get().is_active)

    def test_restore(self):
        entry = self.make()
        self.tick(entry, 1)
        for action in ("archive", "restore"):
            self.client.post(
                reverse("activity_action", args=[entry.activity_id, action]))
        entry.refresh_from_db()
        self.assertEqual(entry.end_date, date(2026, 3, 31))
        self.assertEqual(entry.logs.count(), 1)

    def test_past_months_are_read_only(self):
        entry = self.make(month=2)
        self.client.post(reverse(
            "activity_edit", args=[entry.activity_id, 2026, 2]),
            self.form(name="Changed", start_date="2026-02-01"))
        self.assertEqual(Activity.objects.get().name, "Read")

    def test_copy_previous_month(self):
        entry = self.make(month=2)
        self.tick(entry, 1)
        WeeklyActivity.objects.create(user=self.user, name="Plan", month=2, year=2026)
        self.client.post(reverse("month_setup"),
                         {"year": 2026, "month": 3, "mode": "copy"})
        self.client.post(reverse("month_setup"),
                         {"year": 2026, "month": 3, "mode": "copy"})
        march = MonthlyActivity.objects.get(month=3)
        self.assertEqual((march.target_days, march.logs.count()), (31, 0))
        self.assertEqual(entry.logs.count(), 1)
        self.assertEqual(WeeklyActivity.objects.filter(month=3).count(), 1)


class ReportTests(TrackerTestCase):
    def test_report_reflection_and_exports(self):
        entry = self.make("=HYPERLINK(1) <b>&")
        self.tick(entry, 1, 2)
        url = reverse("report") + "?year=2026&month=3"
        self.client.post(url, {"notes": "Good <month> & more"})
        self.assertEqual(MonthlyReflection.objects.get().notes, "Good <month> & more")
        self.assertContains(self.client.get(url), "Recommendations")
        pdf = self.client.get(reverse("export", args=[2026, 3, "pdf"]))
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        text = self.client.get(
            reverse("export", args=[2026, 3, "csv"])).content.decode("utf-8-sig")
        self.assertIn("'=HYPERLINK", text)
        self.assertIn("11.8%", text)

    def test_empty_report_exports(self):
        for fmt in ("pdf", "csv"):
            response = self.client.get(reverse("export", args=[2026, 7, fmt]))
            self.assertEqual(response.status_code, 200)

    def test_history_comparison(self):
        self.tick(self.make(month=2), 1)
        self.make("Other", month=3)
        response = self.client.get(reverse("history") + "?a=2026-02&b=2026-03")
        self.assertContains(response, "Compare two months")
        self.assertEqual(response.context["comparison"]["a"]["completed"], 1)

    def test_settings_validation(self):
        self.client.post(reverse("settings"), {
            "action": "preferences", "theme": "dark", "timezone": "Asia/Kolkata",
            "activity_limit": 9, "grade_outstanding": 50, "grade_excellent": 80,
            "grade_good": 70, "grade_average": 60, "grade_needs_improvement": 40})
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.activity_limit, 7)
