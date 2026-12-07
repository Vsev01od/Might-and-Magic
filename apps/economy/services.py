from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import F, Sum

from apps.heroes.services import lock_hero, rank_for_xp
from apps.planner.models import Task
from apps.skills.models import Skill
from apps.timelog.models import TimeLog

from .models import LedgerEntry

Kind = LedgerEntry.Kind
Reason = LedgerEntry.Reason


@transaction.atomic
def sync_time_rewards(hero, timelog):
    """Записать недостающие проводки и применить только новые суммы к кэшам."""
    hero = lock_hero(hero)
    log = TimeLog.objects.get(hero=hero, pk=timelog.pk)
    entries = LedgerEntry.objects.filter(timelog=log, reason=Reason.TIME_LOGGED)
    delta = {kind: Decimal(0) for kind in Kind}
    if log.cancelled_at:
        for original in entries:
            _, created = LedgerEntry.objects.get_or_create(
                reverses=original,
                defaults={
                    "hero": hero,
                    "timelog": log,
                    "skill_id": original.skill_id,
                    "task_id": log.task_id,
                    "kind": original.kind,
                    "reason": Reason.REVERSAL,
                    "amount": -original.amount,
                },
            )
            if created:
                delta[original.kind] = -original.amount
    else:
        rates = {
            Kind.XP: settings.XP_PER_HOUR,
            Kind.GOLD: settings.GOLD_PER_HOUR,
            Kind.SKILL_POINTS: settings.SKILL_POINTS_PER_HOUR,
        }
        for kind, rate in rates.items():
            amount = (log.minutes * Decimal(str(rate)) / 60).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
            _, created = entries.get_or_create(
                timelog=log,
                reason=Reason.TIME_LOGGED,
                kind=kind,
                defaults={
                    "hero": hero,
                    "amount": amount,
                    "task_id": log.task_id,
                    "skill_id": log.skill_id if kind == Kind.SKILL_POINTS else None,
                },
            )
            if created:
                delta[kind] = amount
    if not any(delta.values()):
        return False
    previous_rank = hero.rank_id
    hero.xp += delta[Kind.XP]
    hero.gold += delta[Kind.GOLD]
    hero.rank = rank_for_xp(hero.xp)
    hero.save(update_fields=["xp", "gold", "rank"])
    Skill.objects.filter(hero=hero, pk=log.skill_id).update(
        points=F("points") + delta[Kind.SKILL_POINTS]
    )
    return hero.rank_id != previous_rank


@transaction.atomic
def sync_task_reward(hero, task):
    hero = lock_hero(hero)
    task = Task.objects.get(pk=task.pk, plan__hero=hero)
    entries = LedgerEntry.objects.filter(hero=hero, task=task)
    reversed_ids = entries.filter(reverses__isnull=False).values("reverses_id")
    outstanding = entries.filter(reason=Reason.TASK_DONE).exclude(pk__in=reversed_ids).first()
    if task.status == Task.Status.DONE and outstanding is None:
        amount = Decimal(str(settings.TASK_DONE_GOLD_BONUS))
        entries.create(hero=hero, task=task, kind=Kind.GOLD, amount=amount, reason=Reason.TASK_DONE)
    elif task.status == Task.Status.TODO and outstanding is not None:
        amount = -outstanding.amount
        entries.create(
            hero=hero,
            task=task,
            kind=Kind.GOLD,
            amount=amount,
            reason=Reason.REVERSAL,
            reverses=outstanding,
        )
    else:
        return
    hero.gold += amount
    hero.save(update_fields=["gold"])


@transaction.atomic
def reconcile(hero, *, repair=False):
    """Сверить кэши одного героя с журналом в согласованном состоянии."""
    hero = lock_hero(hero)
    entries = LedgerEntry.objects.filter(hero=hero)
    totals = dict(entries.values("kind").annotate(total=Sum("amount")).values_list("kind", "total"))
    points = dict(
        entries.filter(kind=Kind.SKILL_POINTS)
        .values("skill_id")
        .annotate(total=Sum("amount"))
        .values_list("skill_id", "total")
    )
    unit = Decimal("0.0001")
    xp = totals.get(Kind.XP, Decimal(0)).quantize(unit)
    gold = totals.get(Kind.GOLD, Decimal(0)).quantize(unit)
    rank = rank_for_xp(xp)
    differences = []
    for label, saved, expected in (
        ("xp", hero.xp, xp),
        ("gold", hero.gold, gold),
        ("rank", hero.rank_id, rank.pk),
    ):
        if saved != expected:
            differences.append(f"hero {hero.pk} {label}: {saved} → {expected}")
    if differences and repair:
        hero.xp, hero.gold, hero.rank = xp, gold, rank
        hero.save(update_fields=["xp", "gold", "rank"])
    for skill in Skill.objects.filter(hero=hero):
        expected = points.get(skill.pk, Decimal(0)).quantize(unit)
        if skill.points != expected:
            differences.append(f"skill {skill.pk} points: {skill.points} → {expected}")
            if repair:
                skill.points = expected
                skill.save(update_fields=["points"])
    return differences
