from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import F, Sum

from apps.heroes.services import lock_hero, rank_for_xp
from apps.planner.models import GoalStep, Task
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


def _apply_completion_entry(entry):
    if entry.kind == Kind.GOLD:
        entry.hero.gold += entry.amount
        entry.hero.save(update_fields=["gold"])
    else:
        Skill.objects.filter(hero_id=entry.hero_id, pk=entry.skill_id).update(
            points=F("points") + entry.amount
        )


def _sync_completion(hero, *, done, awards, **source):
    entries = LedgerEntry.objects.filter(hero=hero, **source)
    reversed_ids = entries.filter(reverses__isnull=False).values("reverses_id")
    outstanding = list(entries.filter(reason=Reason.TASK_DONE).exclude(pk__in=reversed_ids))
    if done:
        if outstanding:
            return
        for kind, amount, skill_id in awards:
            entry = entries.create(
                hero=hero,
                kind=kind,
                amount=Decimal(str(amount)),
                skill_id=skill_id,
                reason=Reason.TASK_DONE,
                **source,
            )
            _apply_completion_entry(entry)
        return
    for original in outstanding:
        entry = entries.create(
            hero=hero,
            kind=original.kind,
            amount=-original.amount,
            skill_id=original.skill_id,
            reason=Reason.REVERSAL,
            reverses=original,
            **source,
        )
        _apply_completion_entry(entry)


def _skill_award(skill_id):
    return [(Kind.SKILL_POINTS, settings.TASK_DONE_SKILL_POINTS, skill_id)] if skill_id else []


@transaction.atomic
def sync_task_reward(hero, task):
    hero = lock_hero(hero)
    task = Task.objects.get(pk=task.pk, plan__hero=hero)
    awards = [(Kind.GOLD, settings.TASK_DONE_GOLD_BONUS, None), *_skill_award(task.skill_id)]
    _sync_completion(hero, done=task.status == Task.Status.DONE, awards=awards, task=task)


@transaction.atomic
def sync_step_reward(hero, step):
    hero = lock_hero(hero)
    step = GoalStep.objects.get(pk=step.pk, goal__hero=hero)
    if Task.objects.filter(goal_step=step, removed_at=None).exists():
        return
    _sync_completion(
        hero, done=bool(step.done_at), awards=_skill_award(step.skill_id), goal_step=step
    )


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
