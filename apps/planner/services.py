from datetime import date, datetime, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.economy.services import sync_task_reward
from apps.heroes.services import lock_hero
from apps.skills.services import owned_skill
from apps.timelog.models import ActiveTimer

from .models import GoalStep, Task, WeeklyPlan


def week_start(day=None):
    day = day or timezone.localdate()
    return day - timedelta(days=day.weekday())


def daily_tasks(hero, day):
    return (
        Task.objects.filter(plan__hero=hero, scheduled_on=day, removed_at=None)
        .select_related("skill", "goal_step__goal")
        .order_by(F("starts_at").asc(nulls_last=True), "pk")
    )


@transaction.atomic
def create_plan(hero, day=None):
    hero = lock_hero(hero)
    plan, _ = WeeklyPlan.objects.get_or_create(hero=hero, week_start=week_start(day))
    return plan


@transaction.atomic
def approve_plan(hero, plan):
    hero = lock_hero(hero)
    plan = WeeklyPlan.objects.get(pk=plan.pk, hero=hero)
    plan.status = WeeklyPlan.Status.APPROVED
    plan.save(update_fields=["status"])
    return plan


def owned_task(hero, task):
    try:
        return Task.objects.get(pk=task.pk, plan__hero=hero, removed_at=None)
    except Task.DoesNotExist as error:
        raise ValidationError("Задача недоступна.") from error


def _save_fields(hero, task, fields):
    for key in ("title", "estimate_minutes"):
        if key in fields:
            value = fields[key].strip() if key == "title" else fields[key]
            setattr(task, key, Task._meta.get_field(key).clean(value, task))
    if "skill" in fields:
        skill = fields["skill"]
        task.skill = owned_skill(hero, skill, active=skill.pk != task.skill_id) if skill else None
    if "scheduled_on" in fields:
        day = Task._meta.get_field("scheduled_on").clean(fields["scheduled_on"], task)
        if day and week_start(day) != task.plan.week_start:
            task.plan = create_plan(hero, day)
        task.scheduled_on = day
    for key in ("starts_at", "ends_at"):
        if key in fields:
            setattr(task, key, Task._meta.get_field(key).clean(fields[key], task))
    if task.starts_at is not None or task.ends_at is not None:
        if task.scheduled_on is None or task.starts_at is None or task.ends_at is None:
            raise ValidationError("Для временного интервала укажите дату, начало и конец.")
        if task.starts_at >= task.ends_at:
            raise ValidationError("Конец задачи должен быть позже начала.")
        start = datetime.combine(date.min, task.starts_at)
        end = datetime.combine(date.min, task.ends_at)
        task.estimate_minutes = (end - start) // timedelta(minutes=1)
    task.full_clean()
    task.save()
    return task


@transaction.atomic
def create_task(
    hero,
    plan,
    title,
    estimate_minutes,
    skill=None,
    *,
    scheduled_on=None,
    goal_step=None,
    starts_at=None,
    ends_at=None,
    week_of=None,
):
    hero = lock_hero(hero)
    if plan is None:
        plan = create_plan(hero, scheduled_on or week_of)
    if not WeeklyPlan.objects.filter(hero=hero, pk=plan.pk).exists():
        raise ValidationError("План недоступен.")
    if (
        goal_step
        and not GoalStep.objects.filter(
            goal__hero=hero,
            pk=goal_step.pk,
            archived_at=None,
            done_at=None,
        ).exists()
    ):
        raise ValidationError("Шаг недоступен.")
    return _save_fields(
        hero,
        Task(plan=plan, goal_step=goal_step),
        {
            "title": title,
            "estimate_minutes": estimate_minutes,
            "skill": skill,
            "scheduled_on": scheduled_on,
            "starts_at": starts_at,
            "ends_at": ends_at,
        },
    )


@transaction.atomic
def update_task(hero, task, **fields):
    hero = lock_hero(hero)
    task = _save_fields(hero, owned_task(hero, task), fields)
    if task.goal_step_id and ("title" in fields or "skill" in fields):
        changes = {key: getattr(task, key) for key in ("title", "skill") if key in fields}
        GoalStep.objects.filter(pk=task.goal_step_id).update(**changes)
    return task


@transaction.atomic
def complete_task(hero, task):
    hero = lock_hero(hero)
    task = owned_task(hero, task)
    if task.status != Task.Status.DONE:
        task.status = Task.Status.DONE
        task.done_at = timezone.now()
        task.save(update_fields=["status", "done_at"])
        if task.goal_step_id:
            GoalStep.objects.filter(pk=task.goal_step_id).update(done_at=task.done_at)
        sync_task_reward(hero, task)
    return task


@transaction.atomic
def reopen_task(hero, task):
    hero = lock_hero(hero)
    task = owned_task(hero, task)
    if task.status == Task.Status.DONE:
        task.status = Task.Status.TODO
        task.done_at = None
        task.save(update_fields=["status", "done_at"])
        if task.goal_step_id:
            GoalStep.objects.filter(pk=task.goal_step_id).update(done_at=None)
        sync_task_reward(hero, task)
    return task


@transaction.atomic
def delete_task(hero, task):
    hero = lock_hero(hero)
    task = owned_task(hero, task)
    if ActiveTimer.objects.filter(hero=hero, task=task).exists():
        raise ValidationError("Сначала остановите таймер задачи.")
    reopen_task(hero, task)
    task.removed_at = timezone.now()
    task.save(update_fields=["removed_at"])
