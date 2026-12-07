from datetime import date

import pytest
from django.core.exceptions import ValidationError

from apps.accounts.services import register_hero
from apps.economy.models import LedgerEntry
from apps.economy.services import sync_task_reward
from apps.planner.services import (
    approve_plan,
    complete_task,
    create_plan,
    create_task,
    delete_task,
    reopen_task,
    update_task,
)
from apps.skills.services import create_skill
from apps.timelog.services import cancel_timer, log_time, start_timer

pytestmark = pytest.mark.django_db


@pytest.fixture
def hero():
    return register_hero(
        email="plan@example.org", password="West-tower-321", hero_name="Герой"
    ).hero


def test_plan_cycles_and_history(hero, settings):
    plan = create_plan(hero, date(2026, 12, 6))
    assert plan.week_start == date(2026, 11, 30)
    assert create_plan(hero, plan.week_start) == plan
    assert approve_plan(hero, plan).status == "approved"
    skill = create_skill(hero, "Python")
    task = create_task(hero, plan, "Практика", 30, skill)
    assert update_task(hero, task, title="Упражнения", estimate_minutes=60).estimate_minutes == 60
    record = log_time(hero, skill, 60, plan.week_start, task=task).log
    assert record.task == task
    complete_task(hero, task)
    complete_task(hero, task)
    sync_task_reward(hero, task)
    hero.refresh_from_db()
    assert hero.gold == 15
    settings.TASK_DONE_GOLD_BONUS = 12
    reopen_task(hero, task)
    reopen_task(hero, task)
    sync_task_reward(hero, task)
    hero.refresh_from_db()
    assert hero.gold == 5
    complete_task(hero, task)
    hero.refresh_from_db()
    assert hero.gold == 17
    timer = start_timer(hero, skill, task)
    with pytest.raises(ValidationError):
        delete_task(hero, task)
    cancel_timer(hero, timer_id=timer.pk)
    delete_task(hero, task)
    task.refresh_from_db()
    hero.refresh_from_db()
    assert task.removed_at and task.status == "todo"
    assert hero.gold == 5
    assert LedgerEntry.objects.filter(task=task).count() == 11


def test_foreign_plan_task_skill(hero):
    other = register_hero(
        email="two@example.org", password="West-tower-321", hero_name="Другой"
    ).hero
    plan = create_plan(hero)
    task = create_task(hero, plan, "Задача", 30)
    with pytest.raises(ValidationError):
        create_task(other, plan, "Чужая", 15)
    with pytest.raises(ValidationError):
        complete_task(other, task)
    with pytest.raises(ValidationError):
        update_task(hero, task, skill=create_skill(other, "Чужой"))
    with pytest.raises(ValidationError):
        log_time(other, create_skill(other, "Свой"), 5, plan.week_start, task=task)


def test_implicit_plan_and_task_are_one_operation(hero):
    with pytest.raises(ValidationError):
        create_task(hero, None, "", 30)
    assert not hero.weeklyplan_set.exists()
    task = create_task(hero, None, "Первая задача", 30)
    assert task.plan.hero == hero
