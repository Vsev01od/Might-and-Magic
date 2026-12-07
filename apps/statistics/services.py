from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.db.models import Count, Exists, OuterRef, Sum
from django.db.models.functions import TruncDate

from apps.planner.models import GoalStep, Task
from apps.skills.services import skill_color
from apps.timelog.models import TimeLog

ZERO = Decimal(0)
MINUTE_UNIT = Decimal("0.01")


def _logs(hero):
    return TimeLog.objects.filter(hero=hero, cancelled_at=None)


def _completed(hero):
    return Task.objects.filter(plan__hero=hero, removed_at=None, done_at__isnull=False)


def _completed_steps(hero):
    task = Task.objects.filter(goal_step_id=OuterRef("pk"), removed_at=None)
    return GoalStep.objects.filter(goal__hero=hero, done_at__isnull=False).filter(~Exists(task))


def year_activity(hero, year):
    logs = _logs(hero)
    lifetime = logs.aggregate(minutes=Sum("minutes", default=ZERO), sessions=Count("pk"))
    grouped = (
        logs.filter(logged_on__year=year)
        .values("logged_on", "skill_id", "skill__name", "skill__color")
        .annotate(minutes=Sum("minutes"), sessions=Count("pk"))
        .order_by("logged_on", "skill_id")
    )
    days = {}
    skills = {}
    year_minutes = ZERO
    year_sessions = 0
    for row in grouped:
        minutes = row["minutes"].quantize(MINUTE_UNIT)
        skill_id = row["skill_id"]
        color = skill_color(skill_id, row["skill__color"])
        name = row["skill__name"]
        day = days.setdefault(row["logged_on"], {"minutes": ZERO, "leading": ZERO})
        day["minutes"] += minutes
        # The lower skill id wins if the durations are equal.
        if minutes > day["leading"]:
            day.update(leading=minutes, name=name, color=color)
        skill = skills.setdefault(skill_id, {"name": name, "color": color, "minutes": ZERO})
        skill["minutes"] += minutes
        year_minutes += minutes
        year_sessions += row["sessions"]
    completed = set()
    for entries in (_completed(hero), _completed_steps(hero)):
        completed.update(
            entries.filter(done_at__year=year)
            .annotate(day=TruncDate("done_at"))
            .values_list("day", flat=True)
            .distinct()
        )
    return {
        "lifetime_hours": lifetime["minutes"].quantize(MINUTE_UNIT) / 60,
        "lifetime_sessions": lifetime["sessions"],
        "year_hours": year_minutes / 60,
        "year_sessions": year_sessions,
        "active_days": len(days),
        "days": days,
        "task_days": completed,
        "skills": sorted(skills.values(), key=lambda row: (-row["minutes"], row["name"])),
    }


def day_activity(hero, day: date):
    logs = list(_logs(hero).filter(logged_on=day).select_related("skill", "task").order_by("pk"))
    minutes_by_skill = defaultdict(lambda: ZERO)
    for log in logs:
        minutes_by_skill[log.skill] += log.minutes
    return {
        "logs": logs,
        "total": sum(minutes_by_skill.values(), ZERO),
        "by_skill": sorted(minutes_by_skill.items(), key=lambda item: (-item[1], item[0].pk)),
        "completed": _completed(hero)
        .filter(done_at__date=day)
        .select_related("goal_step__goal")
        .order_by("done_at", "pk"),
        "completed_steps": _completed_steps(hero)
        .filter(done_at__date=day)
        .select_related("goal")
        .order_by("done_at", "pk"),
    }
