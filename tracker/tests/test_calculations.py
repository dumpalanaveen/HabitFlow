from datetime import date

from tracker.services import analytics, dates
from tracker.services.recommendations import recommend

from .base import TODAY, TrackerTestCase


class CalendarTests(TrackerTestCase):
    def test_february_and_leap_years(self):
        self.assertEqual(dates.days_in_month(2026, 2), 28)
        self.assertEqual(dates.days_in_month(2028, 2), 29)
        self.assertEqual(dates.days_in_month(2100, 2), 28)
        self.assertEqual(len(dates.week_periods(2026, 2)), 4)
        self.assertEqual(dates.week_periods(2028, 2)[-1][1:],
                         (date(2028, 2, 29), date(2028, 2, 29)))
        self.assertEqual(dates.week_periods(2026, 3)[-1][2].day, 31)

    def test_month_shifting_crosses_years(self):
        self.assertEqual(dates.shift_month(2026, 1, -1), (2025, 12))
        self.assertEqual(dates.shift_month(2026, 12, 1), (2027, 1))


class PercentageTests(TrackerTestCase):
    def month(self, month=3):
        data = analytics.Dataset(self.user, self.today)
        return analytics.month_analytics(data, self.profile, 2026, month)

    def test_current_month_counts_only_up_to_today(self):
        entry = self.make()
        self.tick(entry, *range(1, 11))
        totals = self.month()["totals"]
        self.assertEqual(
            (totals["scheduled"], totals["elapsed"], totals["completed"],
             totals["missed"], totals["pending"]),
            (31, 17, 10, 6, 1))
        self.assertEqual(totals["percentage"], 58.8)

    def test_past_month_uses_every_day(self):
        entry = self.make(month=2)
        self.tick(entry, *range(1, 15))
        self.assertEqual(self.month(2)["totals"]["percentage"], 50.0)

    def test_weekly_periods(self):
        entry = self.make()
        self.tick(entry, 1, 2, 3, 4, 5, 6, 7, 8, 15)
        weeks = self.month()["weeks"]
        self.assertEqual([w["percentage"] for w in weeks],
                         [100.0, 14.3, 33.3, None, None])
        self.assertEqual(weeks[2]["elapsed"], 3)  # 15th to 17th only

    def test_start_date_limits_scheduled_days(self):
        self.make(start=date(2026, 3, 15))
        self.assertEqual(self.month()["totals"]["elapsed"], 3)

    def test_empty_and_future_months_do_not_divide_by_zero(self):
        empty = self.month(4)
        self.assertIsNone(empty["totals"]["percentage"])
        self.assertEqual(empty["grade"], "No data")
        self.make(month=4)
        future = self.month(4)
        self.assertEqual(future["totals"]["elapsed"], 0)
        self.assertEqual(future["totals"]["missed"], 0)
        self.assertEqual(future["remaining_days"], 30)

    def test_perfect_days_best_and_worst(self):
        a, b = self.make("A"), self.make("B")
        self.tick(a, 1, 2, 3)
        self.tick(b, 1, 2)
        result = self.month()
        self.assertEqual(result["streaks"]["perfect_days"], 2)
        self.assertEqual(result["best"]["name"], "A")
        self.assertEqual(result["worst"]["name"], "B")
        self.assertEqual(result["remaining_days"], 14)

    def test_grades_are_configurable(self):
        self.assertEqual(self.profile.grade_for(89.9), "Excellent")
        self.assertEqual(self.profile.grade_for(39.9), "Poor")
        self.profile.grade_outstanding = 85
        self.assertEqual(self.profile.grade_for(86), "Outstanding")

    def test_recommendations_follow_the_data(self):
        self.tick(self.make("Gym"), 1)
        data = analytics.Dataset(self.user, self.today)
        month = analytics.month_analytics(data, self.profile, 2026, 3)
        tips = " ".join(recommend(month, data.totals(2026, 2)))
        self.assertIn('Focus on "Gym"', tips)
        self.assertIn("15 day(s)", tips)


class StreakTests(TrackerTestCase):
    def run_streak(self, done, missed=()):
        days = {date(2026, 3, d): True for d in done}
        days.update({date(2026, 3, d): False for d in missed})
        return analytics.streaks(days, TODAY)

    def test_unfinished_today_keeps_the_streak(self):
        self.assertEqual(self.run_streak([14, 15, 16], [17]), (3, 3))

    def test_missed_day_breaks_the_streak(self):
        self.assertEqual(self.run_streak([10, 11, 12, 15, 16], [13, 14]), (2, 3))
        self.assertEqual(self.run_streak([14, 15], [16, 17]), (0, 2))

    def test_future_days_are_ignored(self):
        self.assertEqual(self.run_streak([16, 17], [18, 19]), (2, 2))

    def test_old_run_is_not_current(self):
        self.assertEqual(self.run_streak([1, 2, 3]), (0, 3))

    def test_streak_continues_across_months(self):
        february = self.make(month=2)
        march = analytics.MonthlyActivity.objects.create(
            user=self.user, activity=february.activity, year=2026, month=3,
            activity_name_snapshot="Read", target_days=31,
            start_date=date(2026, 3, 1), end_date=date(2026, 3, 31))
        self.tick(february, 27, 28)
        self.tick(march, *range(1, 18))
        data = analytics.Dataset(self.user, self.today)
        self.assertEqual(
            analytics.streaks(data.activity_days(march.activity_id), TODAY), (19, 19))
