from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from ..forms import ReflectionForm
from ..models import MonthlyReflection
from ..services import analytics, reports
from .common import context_for, dataset


@login_required
def report_page(request):
    context = context_for(request)
    year, month = context["year"], context["month"]
    reflection = MonthlyReflection.objects.filter(
        user=request.user, year=year, month=month).first()
    form = ReflectionForm(request.POST or None, instance=reflection)
    if request.method == "POST" and form.is_valid():
        MonthlyReflection.objects.update_or_create(
            user=request.user, year=year, month=month,
            defaults={"notes": form.cleaned_data["notes"]})
        messages.success(request, "Reflection saved.")
        return redirect(f"{reverse('report')}?year={year}&month={month}")
    data = dataset(request, context)
    context.update(
        report=reports.build_report(data, context["profile"], year, month),
        payload=analytics.payload(data, context["profile"], year, month),
        form=form,
    )
    return render(request, "tracker/report.html", context)


@login_required
def export_report(request, year, month, file_format):
    context = context_for(request, year, month)
    report = reports.build_report(
        dataset(request, context), context["profile"],
        context["year"], context["month"])
    if file_format == "pdf":
        response = HttpResponse(reports.to_pdf(report), content_type="application/pdf")
    else:
        response = HttpResponse(
            reports.to_csv(report), content_type="text/csv; charset=utf-8")
    filename = f"habit-report-{context['year']}-{context['month']:02d}.{file_format}"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
