from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.economy.services import sync_time_rewards
from apps.heroes.services import lock_hero
from apps.planner.services import owned_task
from apps.skills.services import owned_skill

from .models import ActiveTimer, TimeLog


@dataclass(frozen=True)
class LogResult:
    log: TimeLog
    rank_changed: bool


@transaction.atomic
def log_time(
    hero,
    skill,
    minutes,
    logged_on,
    note="",
    task=None,
    *,
    request_id=None,
    started_at=None,
    ended_at=None,
):
    hero = lock_hero(hero)
    minutes = TimeLog._meta.get_field("minutes").clean(minutes, None)
    logged_on = TimeLog._meta.get_field("logged_on").clean(logged_on, None)
    if request_id:
        previous = TimeLog.objects.filter(hero=hero, request_id=request_id).first()
        if previous:
            if (
                previous.skill_id,
                previous.minutes,
                previous.logged_on,
                previous.note,
                previous.task_id,
            ) != (
                skill.pk,
                minutes,
                logged_on,
                note,
                task.pk if task else None,
            ):
                raise ValidationError(
                    "Эта форма уже отправлена. Обновите страницу для новой записи."
                )
            return LogResult(previous, False)
    skill = owned_skill(hero, skill, active=True)
    if task:
        task = owned_task(hero, task)
    if not 0 < minutes <= settings.MAX_MINUTES_PER_ENTRY:
        raise ValidationError(
            f"За одну запись можно внести больше 0 и до {settings.MAX_MINUTES_PER_ENTRY} минут."
        )
    day = TimeLog.objects.filter(hero=hero, logged_on=logged_on, cancelled_at=None)
    total = day.aggregate(total=Sum("minutes", default=Decimal(0)))["total"]
    if total + minutes > settings.MAX_MINUTES_PER_DAY:
        raise ValidationError(f"Дневной лимит — {settings.MAX_MINUTES_PER_DAY} минут.")
    log = TimeLog.objects.create(
        hero=hero,
        skill=skill,
        task=task,
        minutes=minutes,
        logged_on=logged_on,
        note=note,
        source=TimeLog.Source.TIMER if started_at else TimeLog.Source.MANUAL,
        started_at=started_at,
        ended_at=ended_at,
        request_id=request_id,
    )
    return LogResult(log, sync_time_rewards(hero, log))


@transaction.atomic
def delete_time_log(hero, timelog):
    hero = lock_hero(hero)
    try:
        log = TimeLog.objects.get(pk=timelog.pk, hero=hero)
    except TimeLog.DoesNotExist as error:
        raise ValidationError("Запись недоступна.") from error
    if log.cancelled_at:
        return False
    log.cancelled_at = timezone.now()
    log.save(update_fields=["cancelled_at"])
    return sync_time_rewards(hero, log)


@transaction.atomic
def start_timer(hero, skill, task=None):
    hero = lock_hero(hero)
    skill = owned_skill(hero, skill, active=True)
    if ActiveTimer.objects.filter(hero=hero).exists():
        raise ValidationError("У героя уже работает таймер.")
    return ActiveTimer.objects.create(
        hero=hero,
        skill=skill,
        task=owned_task(hero, task) if task else None,
        started_at=timezone.now(),
    )


def _current_timer(hero, timer_id):
    timers = ActiveTimer.objects.filter(hero=hero)
    if timer_id is not None:
        timers = timers.filter(pk=timer_id)
    timer = timers.select_related("skill").first()
    if timer is None:
        raise ValidationError("Этот таймер уже остановлен.")
    return timer


@transaction.atomic
def stop_timer(hero, *, timer_id=None):
    hero = lock_hero(hero)
    timer = _current_timer(hero, timer_id)
    ended = timezone.now()
    seconds = Decimal(str((ended - timer.started_at).total_seconds()))
    minutes = min(seconds / 60, Decimal(settings.MAX_MINUTES_PER_ENTRY)).quantize(
        Decimal("0.01"), rounding=ROUND_DOWN
    )
    result = log_time(
        hero,
        timer.skill,
        minutes,
        timezone.localdate(ended),
        task=timer.task,
        started_at=timer.started_at,
        ended_at=ended,
    )
    timer.delete()
    return result


@transaction.atomic
def cancel_timer(hero, *, timer_id):
    hero = lock_hero(hero)
    _current_timer(hero, timer_id).delete()
