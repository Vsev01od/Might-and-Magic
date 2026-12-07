from calendar import Calendar
from datetime import date

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_safe

from apps.heroes.models import Hero
from apps.statistics.services import day_activity, year_activity

MONTHS = (
    "Январь",
    "Февраль",
    "Март",
    "Апрель",
    "Май",
    "Июнь",
    "Июль",
    "Август",
    "Сентябрь",
    "Октябрь",
    "Ноябрь",
    "Декабрь",
)
WEEKDAYS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")


def _calendar(year, days, task_days):
    calendar = Calendar()
    for month, name in enumerate(MONTHS, start=1):
        cells = []
        for number in calendar.itermonthdays(year, month):
            if number == 0:
                cells.append(None)
                continue
            day = date(year, month, number)
            cells.append({"date": day, "activity": days.get(day), "completed": day in task_days})
        yield {"name": name, "cells": cells}


@login_required
@require_safe
def statistics_page(request):
    hero = get_object_or_404(Hero, user=request.user)
    today = timezone.localdate()
    raw_day = request.GET.get("date")
    try:
        selected = date.fromisoformat(raw_day) if raw_day else None
        year = selected.year if selected else int(request.GET.get("year", today.year))
        if not 1 <= year <= 9999:
            raise ValueError
    except ValueError as error:
        raise Http404 from error
    if selected is None and year == today.year:
        selected = today
    report = year_activity(hero, year)
    return render(
        request,
        "web/statistics.html",
        {
            "year": year,
            "previous": year - 1 if year > 1 else None,
            "following": year + 1 if year < 9999 else None,
            "today": today,
            "weekdays": WEEKDAYS,
            "months": _calendar(year, report["days"], report["task_days"]),
            "report": report,
            "selected": selected,
            "detail": day_activity(hero, selected) if selected else None,
        },
    )
