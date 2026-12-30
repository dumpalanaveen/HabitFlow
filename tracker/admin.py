from django.contrib import admin

from . import models

for model in (
    models.UserProfile, models.Activity, models.MonthlyActivity, models.ActivityLog,
    models.WeeklyActivity, models.WeeklyActivityLog, models.MonthlyReflection,
):
    admin.site.register(model)
