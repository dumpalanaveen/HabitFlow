from django.contrib.auth import views as auth_views
from django.urls import path, re_path
from django.http import HttpResponse
from django.urls import path

from .views import activities, android, api, auth, pages, reports, workouts
def robots_txt(request):
    content = """User-agent: *
Allow: /
Disallow: /admin/
"""
    return HttpResponse(content, content_type="text/plain")

urlpatterns = [
    path(".well-known/assetlinks.json", android.asset_links, name="asset_links"),
    path("download/android/", android.download, name="android_download"),
    path("", pages.home, name="home"),
    path("dashboard/", pages.dashboard, name="dashboard"),
    path("workouts/", workouts.workouts, name="workouts"),
    path("workouts/sync/", workouts.sync_health, name="sync_health"),
    path("workouts/clear-health/", workouts.clear_health, name="clear_health"),
    path("workouts/<int:pk>/remove/", workouts.remove_workout, name="remove_workout"),
    path("register/", auth.register, name="register"),
    path("login/", auth.PasswordLogin.as_view(), name="login"),
    path("verify-email/", auth.verify_email, name="verify_email"),
    path("login/google/", auth.google_login, name="google_login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),

    path("robots.txt", robots_txt),
    path("tracker/", pages.monthly_tracker, name="tracker"),
    path("analytics/", pages.analytics_page, name="analytics"),
    path("history/", pages.history_page, name="history"),
    path("settings/", pages.settings_page, name="settings"),

    path("activities/", activities.manage, name="manage"),
    path("activities/add/<int:year>/<int:month>/",
         activities.activity_form, name="activity_add"),
    path("activities/<int:activity_id>/edit/<int:year>/<int:month>/",
         activities.activity_form, name="activity_edit"),
    path("activities/<int:replace_id>/replace/<int:year>/<int:month>/",
         activities.activity_form, name="activity_replace"),
    re_path(r"^activities/(?P<activity_id>\d+)/(?P<action>archive|restore|schedule)/$",
            activities.activity_action, name="activity_action"),
    path("month/setup/", activities.month_setup, name="month_setup"),
    path("weekly-tasks/add/", activities.weekly_task_add, name="weekly_add"),
    path("weekly-tasks/<int:task_id>/delete/",
         activities.weekly_task_delete, name="weekly_delete"),

    path("reports/", reports.report_page, name="report"),
    re_path(r"^reports/(?P<year>\d{4})/(?P<month>\d{1,2})/(?P<file_format>pdf|csv)/$",
            reports.export_report, name="export"),

    path("api/toggle/", api.toggle_log, name="api_toggle"),
    path("api/weekly-toggle/", api.toggle_weekly, name="api_weekly"),
    path("api/theme/", api.set_theme, name="api_theme"),
]
