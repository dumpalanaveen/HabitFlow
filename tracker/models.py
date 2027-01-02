"""Database schema. Analytics are derived from these records and never stored."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import F, Q

hex_colour = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Use a colour such as #10b981.")
MONTH_VALIDATORS = [MinValueValidator(1), MaxValueValidator(12)]


def month_constraint(name):
    return models.CheckConstraint(condition=Q(month__gte=1, month__lte=12), name=name)


class UserProfile(models.Model):
    THEMES = [("system", "Match device"), ("light", "Light"), ("dark", "Dark")]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    verified_email = models.EmailField(blank=True, null=True, unique=True)
    verification_hash = models.CharField(max_length=128, blank=True)
    verification_sent = models.DateTimeField(null=True, blank=True)
    verification_attempts = models.PositiveSmallIntegerField(default=0)
    google_sub = models.CharField(max_length=255, unique=True, blank=True, null=True)
    google_picture = models.URLField(max_length=2048, blank=True)
    theme = models.CharField(max_length=10, choices=THEMES, default="light")
    timezone = models.CharField(max_length=64, default=settings.TIME_ZONE)
    activity_limit = models.PositiveSmallIntegerField(
        default=7, validators=[MinValueValidator(1), MaxValueValidator(30)]
    )
    auto_carry_forward = models.BooleanField(
        "Copy last month's activities automatically", default=True
    )
    # Minimum percentage needed for each grade.
    grade_outstanding = models.PositiveSmallIntegerField("Outstanding from", default=90)
    grade_excellent = models.PositiveSmallIntegerField("Excellent from", default=80)
    grade_good = models.PositiveSmallIntegerField("Good from", default=70)
    grade_average = models.PositiveSmallIntegerField("Average from", default=60)
    grade_needs_improvement = models.PositiveSmallIntegerField(
        "Needs Improvement from", default=40
    )

    def grade_for(self, percentage):
        if percentage is None:
            return "No data"
        for label, minimum in (
            ("Outstanding", self.grade_outstanding),
            ("Excellent", self.grade_excellent),
            ("Good", self.grade_good),
            ("Average", self.grade_average),
            ("Needs Improvement", self.grade_needs_improvement),
        ):
            if percentage >= minimum:
                return label
        return "Poor"


class Activity(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="activities"
    )
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=300, blank=True)
    category = models.CharField(max_length=50, blank=True)
    colour = models.CharField(max_length=7, default="#10b981", validators=[hex_colour])
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["user", "is_active"])]

    def __str__(self):
        return self.name


class MonthlyActivity(models.Model):
    """An activity as scheduled in one month, with its own snapshot of name and target."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="monthly_activities",
    )
    activity = models.ForeignKey(
        Activity, on_delete=models.CASCADE, related_name="months"
    )
    month = models.PositiveSmallIntegerField(validators=MONTH_VALIDATORS)
    year = models.PositiveSmallIntegerField()
    activity_name_snapshot = models.CharField(max_length=100)
    category_snapshot = models.CharField(max_length=50, blank=True)
    colour_snapshot = models.CharField(max_length=7, default="#10b981")
    target_days = models.PositiveSmallIntegerField()
    start_date = models.DateField()
    end_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["year", "month", "activity__created_at", "activity_id"]
        indexes = [models.Index(fields=["user", "year", "month"])]
        constraints = [
            models.UniqueConstraint(
                fields=["activity", "year", "month"], name="unique_activity_month"
            ),
            month_constraint("monthly_activity_valid_month"),
            models.CheckConstraint(
                condition=Q(end_date__gte=F("start_date")), name="end_after_start"
            ),
            models.CheckConstraint(
                condition=Q(target_days__gte=1, target_days__lte=31), name="valid_target"
            ),
        ]

    def is_scheduled(self, day):
        return self.start_date <= day <= self.end_date

    def __str__(self):
        return f"{self.activity_name_snapshot} ({self.month}/{self.year})"


class ActivityLog(models.Model):
    monthly_activity = models.ForeignKey(
        MonthlyActivity, on_delete=models.CASCADE, related_name="logs"
    )
    date = models.DateField()
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["date"])]
        constraints = [
            models.UniqueConstraint(
                fields=["monthly_activity", "date"], name="unique_log_per_day"
            )
        ]


class WeeklyActivity(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="weekly_activities",
    )
    name = models.CharField(max_length=100)
    month = models.PositiveSmallIntegerField(validators=MONTH_VALIDATORS)
    year = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "name", "year", "month"], name="unique_weekly_task"
            ),
            month_constraint("weekly_activity_valid_month"),
        ]


class WeeklyActivityLog(models.Model):
    weekly_activity = models.ForeignKey(
        WeeklyActivity, on_delete=models.CASCADE, related_name="logs"
    )
    week_number = models.PositiveSmallIntegerField()
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["weekly_activity", "week_number"], name="unique_weekly_log"
            ),
            models.CheckConstraint(
                condition=Q(week_number__gte=1, week_number__lte=5),
                name="valid_week_number",
            ),
        ]


class MonthlyReflection(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reflections"
    )
    month = models.PositiveSmallIntegerField(validators=MONTH_VALIDATORS)
    year = models.PositiveSmallIntegerField()
    notes = models.TextField(blank=True, max_length=5000)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "year", "month"], name="unique_reflection"
            ),
            month_constraint("reflection_valid_month"),
        ]


class Workout(models.Model):
    TYPES = [(name, name) for name in (
        "Walking", "Running", "Cycling", "Strength", "Swimming", "Yoga", "Other"
    )]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField()
    kind = models.CharField(max_length=16, choices=TYPES)
    minutes = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(1440)])

    class Meta:
        ordering = ["-date", "-id"]
        indexes = [models.Index(fields=["user", "date"])]


class HealthDay(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField()
    steps = models.PositiveIntegerField(null=True)
    minutes = models.PositiveSmallIntegerField(null=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(fields=["user", "date"], name="unique_health_day"),
        ]
