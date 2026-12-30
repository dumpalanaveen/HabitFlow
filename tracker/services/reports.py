"""Monthly report data plus CSV and PDF export."""
import csv
import io
from xml.sax.saxutils import escape

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Circle, Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from ..models import MonthlyReflection
from .analytics import month_analytics
from .dates import month_label, shift_month
from .recommendations import recommend

GREEN, RED, AMBER = (colors.HexColor(c) for c in ("#059669", "#f87171", "#f59e0b"))


def build_report(data, profile, year, month):
    current = month_analytics(data, profile, year, month)
    previous_key = shift_month(year, month, -1)
    previous = data.totals(*previous_key)
    change = None
    if current["totals"]["percentage"] is not None and previous["percentage"] is not None:
        change = round(current["totals"]["percentage"] - previous["percentage"], 1)
    reflection = MonthlyReflection.objects.filter(
        user=data.user, year=year, month=month
    ).first()
    return {
        "month": current,
        "previous": previous,
        "previous_label": month_label(*previous_key),
        "change": change,
        "notes": reflection.notes if reflection else "",
        "recommendations": recommend(current, previous),
    }


def show(value):
    return "-" if value is None else f"{value}%"


def named(item):
    return f"{item['name']} ({item['percentage']}%)" if item else "-"


def summary_rows(report):
    month, totals = report["month"], report["month"]["totals"]
    streak = month["streaks"]
    return [
        ["Month", month["label"]],
        ["Overall completion", show(totals["percentage"])],
        ["Grade", month["grade"]],
        ["Completed", totals["completed"]],
        ["Missed", totals["missed"]],
        ["Still pending today", totals["pending"]],
        ["Perfect days", streak["perfect_days"]],
        ["Longest perfect-day streak", streak["month_longest_perfect"]],
        ["Longest activity streak", streak["month_longest_activity"]],
        ["Best activity", named(month["best"])],
        ["Lowest activity", named(month["worst"])],
        [f"Previous month ({report['previous_label']})",
         show(report["previous"]["percentage"])],
        ["Change (points)", "-" if report["change"] is None else report["change"]],
    ]


ACTIVITY_HEADER = ["Activity", "Completed", "Missed", "Scheduled so far",
                   "Completion", "Target"]
WEEK_HEADER = ["Week", "Days", "Completed", "Missed", "Scheduled so far", "Completion"]


def activity_table(report):
    return [
        [a["name"], a["completed"], a["missed"], a["elapsed"],
         show(a["percentage"]), a["target"]]
        for a in report["month"]["activities"]
    ]


def week_table(report):
    return [
        [w["number"], f"{w['start']}-{w['end']}", w["completed"], w["missed"],
         w["elapsed"], show(w["percentage"])]
        for w in report["month"]["weeks"]
    ]


def safe_cell(value):
    """Stop spreadsheet programs treating user text as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return value if value == "-" else "'" + value
    return value


def to_csv(report):
    buffer = io.StringIO()
    writer = csv.writer(buffer)

    def rows(items):
        writer.writerows([[safe_cell(v) for v in row] for row in items])

    rows([["Monthly performance report"]] + summary_rows(report) + [[]])
    rows([ACTIVITY_HEADER] + activity_table(report) + [[]])
    rows([WEEK_HEADER] + week_table(report) + [[]])
    rows([["Daily", "Completed", "Scheduled", "Completion"]] + [
        [d["date"], d["completed"], d["scheduled"], show(d["percentage"])]
        for d in report["month"]["days"] if not d["future"]
    ] + [[]])
    rows([["Recommendations"]] + [[t] for t in report["recommendations"]] + [[]])
    rows([["Reflection"], [report["notes"]]])
    # The byte-order mark makes Excel read UTF-8 correctly.
    return "\ufeff" + buffer.getvalue()


def doughnut(totals):
    drawing = Drawing(160, 140)
    values = [totals["completed"], totals["missed"], totals["pending"]]
    if not sum(values):
        drawing.add(String(80, 65, "No data", textAnchor="middle"))
        return drawing
    pie = Pie()
    pie.x, pie.y, pie.width, pie.height = 20, 10, 120, 120
    pie.data = [v for v in values if v]
    pie.slices.strokeColor = colors.white
    used = [c for c, v in zip((GREEN, RED, AMBER), values) if v]
    for index, colour in enumerate(used):
        pie.slices[index].fillColor = colour
    drawing.add(pie)
    drawing.add(Circle(80, 70, 38, fillColor=colors.white, strokeColor=None))
    drawing.add(String(80, 65, show(totals["percentage"]), textAnchor="middle",
                       fontName="Helvetica-Bold", fontSize=15))
    return drawing


def bar_chart(labels, values, width, colour):
    drawing = Drawing(width, 140)
    chart = VerticalBarChart()
    chart.x, chart.y, chart.width, chart.height = 28, 20, width - 36, 110
    chart.data = [[v or 0 for v in values]]
    chart.categoryAxis.categoryNames = labels
    chart.categoryAxis.labels.fontSize = 7
    chart.valueAxis.valueMin, chart.valueAxis.valueMax = 0, 100
    chart.valueAxis.valueStep = 25
    chart.bars[0].fillColor = colour
    chart.bars[0].strokeColor = None
    drawing.add(chart)
    return drawing


def to_pdf(report):
    buffer = io.BytesIO()
    styles = getSampleStyleSheet()
    month = report["month"]
    document = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=40, rightMargin=40, topMargin=36,
        bottomMargin=36, title=f"Performance report - {month['label']}",
    )

    def table(rows, widths, header=True):
        cells = [[Paragraph(escape(str(v)), styles["BodyText"]) for v in r] for r in rows]
        result = Table(cells, colWidths=widths, repeatRows=int(header))
        style = [("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d1d5db")),
                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
        if header:
            style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d1fae5")))
        result.setStyle(TableStyle(style))
        return result

    def heading(text):
        return Paragraph(text, styles["Heading2"])

    story = [
        Paragraph(f"Monthly performance report: {month['label']}", styles["Title"]),
        table(summary_rows(report), [210, 300], header=False),
        heading("Completed, missed and pending"),
        Table([[doughnut(month["totals"]), bar_chart(
            [f"Week {w['number']}" for w in month["weeks"]],
            [w["percentage"] for w in month["weeks"]], 340, colors.HexColor("#3b82f6"),
        )]], colWidths=[170, 345]),
        Paragraph("Green: completed. Red: missed. Amber: pending today. "
                  "Bars: weekly completion %.", styles["Italic"]),
        heading("Daily completion %"),
        bar_chart([str(d["day"]) for d in month["days"]],
                  [d["percentage"] for d in month["days"]], 515, GREEN),
    ]
    if month["activities"]:
        story += [heading("Activities"), table(
            [ACTIVITY_HEADER] + activity_table(report), [190, 65, 55, 75, 75, 55])]
    story += [heading("Weekly breakdown"), table(
        [WEEK_HEADER] + week_table(report), [50, 70, 85, 70, 120, 120])]
    story += [heading("Recommendations")]
    story += [Paragraph("• " + escape(t), styles["BodyText"])
              for t in report["recommendations"]]
    story += [heading("Personal reflection"), Paragraph(
        escape(report["notes"] or "No notes recorded.").replace("\n", "<br/>"),
        styles["BodyText"]), Spacer(1, 12)]
    document.build(story)
    return buffer.getvalue()
