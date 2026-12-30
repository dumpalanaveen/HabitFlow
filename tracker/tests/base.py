"""Shared fixtures. "Today" is frozen so results never depend on the real clock."""
import json
from datetime import date
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from tracker.models import Activity, ActivityLog
from tracker.services import planning

TODAY = date(2026, 3, 17)


class TrackerTestCase(TestCase):
    today = TODAY

    def setUp(self):
        patcher = mock.patch(
            "tracker.services.dates.today_for", side_effect=lambda profile: self.today)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.user = User.objects.create_user("asha", password="Str0ng!pass-123")
        self.profile = planning.profile_for(self.user)
        self.client.force_login(self.user)

    def make(self, name="Read", year=2026, month=3, user=None, start=None):
        activity = Activity.objects.create(user=user or self.user, name=name)
        return planning.schedule(activity, year, month, start)

    def tick(self, entry, *days):
        for day in days:
            ActivityLog.objects.create(
                monthly_activity=entry, is_completed=True,
                date=date(entry.year, entry.month, day))

    def post_json(self, name, body):
        return self.client.post(
            reverse(name), json.dumps(body), content_type="application/json")
