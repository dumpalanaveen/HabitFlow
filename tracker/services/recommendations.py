"""Rule-based advice generated from real tracking data (no external AI service)."""
import calendar
from datetime import date

LOW_RATE = 60          # activities below this need attention
WEEK_DROP = 10         # percentage-point fall that counts as a decline
MONTH_CHANGE = 5       # percentage-point change worth mentioning


def weekday_averages(days):
    """Average completion per weekday, only for weekdays seen at least twice."""
    scores = {}
    for day in days:
        # Today is left out because it may still be unfinished.
        if day["percentage"] is not None and day["past"]:
            weekday = date.fromisoformat(day["date"]).weekday()
            scores.setdefault(weekday, []).append(day["percentage"])
    return {
        calendar.day_name[w]: round(sum(v) / len(v), 1)
        for w, v in scores.items() if len(v) >= 2
    }


def recommend(month, previous_totals):
    totals = month["totals"]
    if not totals["elapsed"]:
        return ["There is no tracking data for this month yet. Tick your first "
                "activity to start building insights."]
    tips = []
    rows = [a for a in month["activities"] if a["elapsed"]]

    weak = sorted(
        (a for a in rows if a["percentage"] < LOW_RATE), key=lambda a: a["percentage"]
    )
    for activity in weak[:3]:
        tips.append(
            f"Focus on \"{activity['name']}\": {activity['percentage']}% completion. "
            "Try a smaller version of it or a fixed time of day."
        )

    most_missed = max(rows, key=lambda a: a["missed"], default=None)
    if most_missed and most_missed["missed"]:
        tips.append(
            f"Most frequently missed: \"{most_missed['name']}\" "
            f"({most_missed['missed']} day(s))."
        )

    days = [dict(d, past=d["date"] < month["today"]) for d in month["days"]]
    averages = weekday_averages(days)
    if len(averages) > 1:
        best = max(averages, key=averages.get)
        worst = min(averages, key=averages.get)
        if averages[best] > averages[worst]:
            tips.append(
                f"{best} is your most productive weekday ({averages[best]}%). "
                f"Plan extra support for {worst} ({averages[worst]}%)."
            )

    finished = [w for w in month["weeks"]
                if w["complete"] and w["percentage"] is not None and w["elapsed"] >= 3]
    if len(finished) >= 2:
        before, after = finished[-2], finished[-1]
        if before["percentage"] - after["percentage"] >= WEEK_DROP:
            tips.append(
                f"Performance fell from {before['percentage']}% in week "
                f"{before['number']} to {after['percentage']}% in week "
                f"{after['number']}. Review what changed."
            )

    if previous_totals and previous_totals["percentage"] is not None:
        change = round(totals["percentage"] - previous_totals["percentage"], 1)
        if change >= MONTH_CHANGE:
            tips.append(f"Up {change} points on last month. Keep the same routine.")
        elif change <= -MONTH_CHANGE:
            tips.append(
                f"Down {abs(change)} points on last month. Consider fewer or "
                "easier activities for a while."
            )

    out_of_reach = [
        a["name"] for a in month["activities"]
        # "Every day" targets are skipped: one miss would always flag them.
        if a["target"] < a["scheduled"]
        and a["target"] - a["completed"] > a["remaining_scheduled"]
    ]
    if out_of_reach:
        tips.append(
            "The monthly target can no longer be met for: "
            f"{', '.join(out_of_reach)}. Set realistic targets next month."
        )

    if totals["percentage"] >= 90:
        tips.append("Outstanding consistency. You could raise a target or add a habit.")
    return tips or ["Steady month. Keep going and aim for one more perfect day."]
