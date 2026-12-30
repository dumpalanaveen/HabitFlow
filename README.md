<<<<<<< HEAD
# HabitFlow: Personal Monthly Habit and Activity Tracker

A Django + SQLite web app that combines a paper-style monthly habit sheet with an analytics dashboard.
Chart.js, Lucide icons and the Inter font are bundled, so it runs without internet access once installed.

## Run it locally

Requires Python 3.10 or newer.

**Windows (PowerShell)**

```powershell
cd habit_tracker
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py runserver
```

**macOS / Linux**

```bash
cd habit_tracker
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver
```

Open http://127.0.0.1:8000 and choose **Create an account**. Run the tests with `manage.py test`.
For the admin site at `/admin/`, run `manage.py createsuperuser`.

After changing `models.py`: `manage.py makemigrations`, then `manage.py migrate`.
To back up your data, copy `db.sqlite3`.

## Architecture

```
Browser ── HTML pages ──> views ──> services ──> models ──> SQLite
   └────── fetch (JSON) ─> views/api.py ─┘
```

Views handle requests, `services/` holds the business rules, and JavaScript only draws what the server calculated.

```
config/                 settings, root URLs, WSGI
tracker/
  models.py             database schema and constraints
  forms.py              server-side validation
  urls.py
  views/                auth, pages, activities, api, reports
  services/
    dates.py            calendar, week periods, time zone
    analytics.py        percentages, streaks, weekly and monthly figures
    planning.py         create, edit, archive, carry forward
    recommendations.py  rule-based advice
    reports.py          report data, PDF and CSV
  templates/            pages
  static/tracker/       CSS, JavaScript, bundled libraries
  migrations/  tests/
```

## How numbers are calculated

| Term | Meaning |
|---|---|
| Scheduled | Each activity on each day between its start and end date |
| Completion % | Completed ÷ scheduled up to today (the whole month for past months) |
| Missed | An unticked day **before** today |
| Pending | An unticked activity today. It counts in the percentage but not as missed |
| Perfect day | Every activity scheduled that day is ticked |
| Streak | Consecutive calendar days. An unfinished today does not break it |
| Current / longest streak cards | Perfect-day streaks. Per-activity streaks are on Analytics |
| Most / least consistent | Completion rate over the activity's whole history |
| Target | A monthly goal of N days, shown as progress. The activity still appears every day |
| Weeks | Days 1-7, 8-14, 15-21, 22-28, 29 to month end |

## Behaviour to know about

- **Activities added mid-month start today**, so earlier days are not marked missed.
  To fill them in, open Manage Activities, edit the activity and move its start date back.
- **A new month starts empty** and offers *Copy from previous month* or *Start fresh*.
  Turn on automatic copying in Settings if you prefer.
- **Past months are a record.** You can tick past days and add missing activities, but not rename or re-target old entries.
- **Archive** stops an activity from today. **Restore** brings it back for the whole current month,
  so the days in between count, and its target resets to every scheduled day.
- **PDF export** uses a Latin-only font. Names in Hindi, Punjabi and similar scripts will not print correctly in the PDF;
  CSV and the web pages show them properly.

## Deploying later

1. Set `DJANGO_DEBUG=False`, a long random `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`
   and `DJANGO_CSRF_TRUSTED_ORIGINS` (see `.env.example`).
2. Run `manage.py collectstatic` and have your web server serve `staticfiles/` at `/static/`.
3. Run `config.wsgi` with a production server (Gunicorn or Waitress) behind HTTPS.
4. Run `manage.py check --deploy`.

Not included: login rate limiting and password reset by email. Add both before opening it to the public.
=======
# HabitFlow
>>>>>>> e39cd2997625d3728bf764e1f869b7c071c411ed
