from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

from apps.heroes.models import Rank
from apps.planner.services import daily_tasks, week_start
from apps.skills.models import Skill
from apps.timelog.models import ActiveTimer, TimeLog


def hourly_rates():
    return {
        "xp": settings.XP_PER_HOUR,
        "gold": settings.GOLD_PER_HOUR,
        "points": settings.SKILL_POINTS_PER_HOUR,
    }


def dashboard(hero):
    today = timezone.localdate()
    monday = week_start(today)
    minutes = TimeLog.objects.filter(
        hero=hero,
        cancelled_at=None,
        logged_on__gte=monday,
        logged_on__lt=monday + timedelta(days=7),
    ).aggregate(value=Sum("minutes", default=Decimal(0)))["value"]
    next_rank = Rank.objects.filter(min_xp__gt=hero.rank.min_xp).order_by("min_xp").first()
    progress = (
        int(100 * (hero.xp - hero.rank.min_xp) / (next_rank.min_xp - hero.rank.min_xp))
        if next_rank
        else 100
    )
    tasks = list(daily_tasks(hero, today))
    pending = [task for task in tasks if not task.done_at]
    return {
        "hero": hero,
        "monday": monday,
        "hours": minutes / 60,
        "next_rank": next_rank,
        "progress": progress,
        "remaining": next_rank.min_xp - hero.xp if next_rank else 0,
        "has_skills": Skill.objects.filter(hero=hero, is_archived=False).exists(),
        "today": today,
        "today_total": len(tasks),
        "today_done": len(tasks) - len(pending),
        "today_pending": pending[:5],
        "timer": ActiveTimer.objects.filter(hero=hero).select_related("skill").first(),
    }
