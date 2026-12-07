from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.accounts.services import register_hero
from apps.economy.models import LedgerEntry
from apps.goals import services as goals
from apps.planner import services
from apps.planner.models import Goal, GoalStep, Task
from apps.skills.services import create_skill
from apps.statistics.services import day_activity, year_activity
from apps.timelog.services import delete_time_log, log_time

pytestmark = pytest.mark.django_db
DAY = date(2026, 12, 7)


@pytest.fixture
def hero():
    return register_hero(
        email="goals@example.org", password="West-tower-321", hero_name="Строитель"
    ).hero


def test_goal_supports_long_tree_order_and_moves(hero):
    goal = goals.save_goal(hero, title="Сделать игру")
    first = goals.save_step(hero, goal, title="Модели", position=10)
    second = goals.save_step(hero, goal, title="Звук", position=20)
    parent = first
    for index in range(100):
        parent = goals.save_step(hero, goal, title=f"Шаг {index + 1}", parent=parent)
    rows = goals.step_tree(goal)
    assert len(rows) == 102
    assert [row.step for row in rows if row.depth == 0] == [first, second]
    with pytest.raises(ValidationError, match="собственную ветку"):
        goals.save_step(hero, goal, step=first, title=first.title, parent=parent)
    with pytest.raises(ValidationError, match="вложенные"):
        goals.archive_step(hero, first)
    goals.save_step(hero, goal, step=parent, parent=second, title="Финальный звук")
    assert goals.step_tree(goal)[-1].step.title == "Финальный звук"
    goals.archive_step(hero, parent)
    assert len(goals.step_tree(goal)) == 101


def test_scheduled_step_is_one_task_and_keeps_completion_and_reward_in_sync(hero):
    skill = create_skill(hero, "Геймдев")
    goal = goals.save_goal(hero, title="Игра", skills=[skill])
    step = goals.save_step(hero, goal, title="Стол", skill=skill)
    task = goals.schedule_step(hero, step, day=DAY, estimate_minutes=60)
    with pytest.raises(ValidationError, match="из плана"):
        goals.archive_step(hero, step)
    moved = goals.schedule_step(hero, step, day=date(2026, 12, 16), estimate_minutes=90)
    assert moved.pk == task.pk and moved.plan.week_start == date(2026, 12, 14)
    goals.save_step(hero, goal, step=step, title="Модель стола", skill=skill)
    moved.refresh_from_db()
    assert moved.title == "Модель стола"
    services.update_task(hero, moved, title="Модель стола с текстурой")
    step.refresh_from_db()
    assert step.title == "Модель стола с текстурой"
    services.complete_task(hero, moved)
    goals.set_step_done(hero, step, True)
    step.refresh_from_db()
    hero.refresh_from_db()
    assert step.done_at and hero.gold == 10
    assert LedgerEntry.objects.count() == 2
    goals.set_step_done(hero, step, False)
    hero.refresh_from_db()
    step.refresh_from_db()
    assert step.done_at is None and hero.gold == 0
    services.delete_task(hero, task)
    assert goals.scheduled_task(step) is None
    assert goals.schedule_step(hero, step, day=DAY, estimate_minutes=60).pk != task.pk


def test_goal_and_day_web_flow_and_cross_hero_access(hero, client):
    skill = create_skill(hero, "3D")
    client.force_login(hero.user)
    response = client.post(reverse("web:goal-new"), {"title": "Игра", "skills": [skill.pk]})
    assert response.status_code == 302
    goal = Goal.objects.get()
    assert goal.skills.get() == skill
    assert client.get(reverse("web:goals")).status_code == 200
    assert (
        client.post(
            reverse("web:step-new", args=[goal.pk]), {"title": "Стол", "skill": skill.pk}
        ).status_code
        == 302
    )
    step = GoalStep.objects.get()
    assert (
        client.post(
            reverse("web:step-schedule", args=[step.pk]),
            {"day": DAY.isoformat(), "estimate_minutes": 30},
        ).status_code
        == 302
    )
    goal_page = client.get(response.url)
    assert "Дерево шагов" in goal_page.content.decode()
    task = Task.objects.get()
    day_url = reverse("web:day") + "?date=" + DAY.isoformat()
    assert "Стол" in client.get(day_url).content.decode()
    assert "Стол" in client.get(reverse("web:plan"), {"week": DAY.isoformat()}).content.decode()
    assert client.post(day_url, {"title": "Упражнение", "estimate_minutes": 20}).status_code == 302
    response = client.get(reverse("web:time"), {"task": task.pk})
    assert response.context["form"].initial["task"] == task.pk
    endpoint = reverse("web:task-action", args=[task.pk, "done"]) + "?from=day"
    assert client.post(endpoint).url == day_url
    step.refresh_from_db()
    assert step.done_at
    stranger = register_hero(
        email="stranger@example.org", password="East-tower-321", hero_name="Бард"
    )
    client.force_login(stranger)
    assert client.get(reverse("web:goal", args=[goal.pk])).status_code == 404
    assert client.post(reverse("web:step-action", args=[step.pk, "done"])).status_code == 404
    assert "Стол" not in client.get(day_url).content.decode()
    with pytest.raises(ValidationError):
        goals.save_goal(stranger.hero, title="Чужой навык", skills=[skill])
    with pytest.raises(ValidationError):
        goals.save_step(stranger.hero, goal, title="Чужая цель")


def test_statistics_aggregates_minutes_and_details_and_ignores_cancellations(hero, client):
    python = create_skill(hero, "Python", color="ocean")
    sport = create_skill(hero, "Спорт", color="amber")
    log_time(hero, python, 20, DAY, "Функции")
    log_time(hero, python, 40, DAY, "Циклы")
    log_time(hero, sport, 50, DAY)
    cancelled = log_time(hero, sport, 120, DAY).log
    delete_time_log(hero, cancelled)
    log_time(hero, sport, 12, date(2025, 12, 31))
    python.refresh_from_db()
    assert python.points == 1
    task = services.create_task(hero, None, "Сдать работу", 30, scheduled_on=DAY)
    goal = goals.save_goal(hero, title="Личный проект")
    step = goals.save_step(hero, goal, title="Выбрать тему")
    fixed = timezone.make_aware(datetime(2026, 12, 7, 12))
    with patch("apps.planner.services.timezone.now", return_value=fixed):
        services.complete_task(hero, task)
        goals.set_step_done(hero, step, True)
    stats = year_activity(hero, 2026)
    assert stats["lifetime_sessions"] == 4 and stats["year_sessions"] == 3
    assert stats["active_days"] == 1 and DAY in stats["task_days"]
    assert stats["days"][DAY]["color"] == "ocean"
    assert stats["days"][DAY]["minutes"] == Decimal("110")
    detail = day_activity(hero, DAY)
    assert detail["completed"].get() == task
    assert detail["completed_steps"].get() == step
    client.force_login(hero.user)
    url = reverse("web:statistics")
    response = client.get(url, {"date": DAY.isoformat()})
    assert response.status_code == 200
    html = response.content.decode()
    for part in (
        "color-ocean has-completed",
        'aria-current="date"',
        "Функции",
        "Циклы",
        "Сдать работу",
        "Январь",
        "Декабрь",
    ):
        assert part in html
    assert client.get(url, {"year": 2024}).status_code == 200
    assert client.get(url, {"date": "2026-02-29"}).status_code == 404
