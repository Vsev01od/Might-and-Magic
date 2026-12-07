from collections import defaultdict
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.economy.services import sync_step_reward
from apps.heroes.services import lock_hero
from apps.planner import services as planner
from apps.planner.models import Goal, GoalStep, Task
from apps.skills.services import owned_skill


def owned_goal(hero, goal):
    try:
        return Goal.objects.get(hero=hero, pk=goal.pk)
    except Goal.DoesNotExist as error:
        raise ValidationError("Цель недоступна.") from error


def owned_step(hero, step):
    try:
        return GoalStep.objects.get(goal__hero=hero, pk=step.pk, archived_at=None)
    except GoalStep.DoesNotExist as error:
        raise ValidationError("Шаг недоступен.") from error


@transaction.atomic
def save_goal(hero, *, title, description="", skills=(), due_on=None, goal=None):
    hero = lock_hero(hero)
    goal = owned_goal(hero, goal) if goal else Goal(hero=hero)
    goal.title = title.strip()
    goal.description = description
    goal.due_on = due_on
    selected = [owned_skill(hero, skill) for skill in skills]
    goal.full_clean()
    goal.save()
    goal.skills.set(selected)
    return goal


@transaction.atomic
def save_step(
    hero,
    goal,
    *,
    title,
    description="",
    position=0,
    skill=None,
    parent=None,
    due_on=None,
    step=None,
):
    hero = lock_hero(hero)
    goal = owned_goal(hero, goal)
    step = owned_step(hero, step) if step else GoalStep(goal=goal)
    if step.goal_id != goal.pk:
        raise ValidationError("Шаг относится к другой цели.")
    if parent:
        parent = owned_step(hero, parent)
        if parent.goal_id != goal.pk:
            raise ValidationError("Выберите раздел этой цели.")
        parents = dict(GoalStep.objects.filter(goal=goal).values_list("pk", "parent_id"))
        ancestor = parent.pk
        while ancestor is not None:
            if ancestor == step.pk:
                raise ValidationError("Шаг нельзя переместить в собственную ветку.")
            ancestor = parents[ancestor]
    step.title = title.strip()
    step.description = description
    step.position = position
    step.due_on = due_on
    step.parent = parent
    step.skill = owned_skill(hero, skill) if skill else None
    step.full_clean()
    step.save()
    Task.objects.filter(goal_step=step, removed_at=None).update(title=step.title, skill=step.skill)
    return step


def scheduled_task(step):
    return Task.objects.filter(goal_step=step, removed_at=None).select_related("plan").first()


@transaction.atomic
def schedule_step(hero, step, *, day, estimate_minutes):
    hero = lock_hero(hero)
    step = owned_step(hero, step)
    current = scheduled_task(step)
    if step.done_at and not current:
        raise ValidationError("Сначала верните выполненный шаг в работу.")
    fields = {"scheduled_on": day, "estimate_minutes": estimate_minutes}
    if current:
        return planner.update_task(hero, current, **fields)
    return planner.create_task(
        hero,
        None,
        step.title,
        skill=step.skill if step.skill and not step.skill.is_archived else None,
        goal_step=step,
        **fields,
    )


@transaction.atomic
def set_step_done(hero, step, done):
    hero = lock_hero(hero)
    step = owned_step(hero, step)
    task = scheduled_task(step)
    if task:
        if done:
            planner.complete_task(hero, task)
        else:
            planner.reopen_task(hero, task)
    elif bool(step.done_at) != done:
        step.done_at = timezone.now() if done else None
        step.save(update_fields=["done_at"])
        sync_step_reward(hero, step)


@transaction.atomic
def archive_step(hero, step):
    hero = lock_hero(hero)
    step = owned_step(hero, step)
    if step.children.filter(archived_at=None).exists():
        raise ValidationError("Сначала перенесите или архивируйте вложенные шаги.")
    if scheduled_task(step):
        raise ValidationError("Сначала уберите шаг из плана дня или недели.")
    step.archived_at = timezone.now()
    step.save(update_fields=["archived_at"])


@dataclass(frozen=True)
class StepRow:
    step: GoalStep
    depth: int
    task: Task | None


def step_tree(goal):
    steps = GoalStep.objects.filter(goal=goal, archived_at=None).select_related("skill", "parent")
    tasks = {
        task.goal_step_id: task
        for task in Task.objects.filter(goal_step__goal=goal, removed_at=None).select_related(
            "plan"
        )
    }
    children = defaultdict(list)
    for step in steps.order_by("position", "pk"):
        children[step.parent_id].append(step)
    rows = []
    stack = [(step, 0) for step in reversed(children[None])]
    while stack:
        step, depth = stack.pop()
        rows.append(StepRow(step, min(depth, 4), tasks.get(step.pk)))
        stack.extend((child, depth + 1) for child in reversed(children[step.pk]))
    return rows
