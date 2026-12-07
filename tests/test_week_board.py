from datetime import date, time
from html.parser import HTMLParser

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.accounts.services import register_hero
from apps.economy.models import LedgerEntry
from apps.economy.services import reconcile, sync_step_reward
from apps.goals import services as goals
from apps.planner import services as planner
from apps.planner.models import Goal, GoalStep, Task
from apps.skills.services import create_skill

pytestmark = pytest.mark.django_db
MONDAY = date(2026, 12, 7)
TUESDAY = date(2026, 12, 8)


@pytest.fixture
def hero():
    return register_hero(
        email="schedule@example.org", password="West-tower-321", hero_name="Строитель"
    ).hero


class MainNavigation(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_nav = False
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "nav":
            self.in_nav = dict(attrs).get("class") == "main-nav"
        elif tag == "a" and self.in_nav:
            self.links.append(dict(attrs)["href"])

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_nav = False


def test_week_nav_day_editor_and_profile(hero, client):
    client.force_login(hero.user)
    skill = create_skill(hero, "3D")
    week_url = reverse("web:plan") + "?week=" + MONDAY.isoformat()
    day_url = reverse("web:day") + "?date=" + TUESDAY.isoformat()
    empty = client.get(week_url)
    assert len(empty.context["cards"]) == 7
    parser = MainNavigation()
    parser.feed(empty.content.decode())
    assert parser.links == [
        reverse(f"web:{name}")
        for name in ("hero", "statistics", "goals", "plan", "chat", "profile")
    ]
    assert day_url in empty.content.decode()
    assert (
        client.post(
            day_url,
            {
                "title": "Модель стола",
                "skill": skill.pk,
                "starts_at": "09:15",
                "ends_at": "10:00",
            },
        ).status_code
        == 302
    )
    task = Task.objects.get()
    assert task.estimate_minutes == 45 and task.scheduled_on == TUESDAY
    assert (
        client.post(week_url, {"action": "add", "title": "Подготовить референсы"}).status_code
        == 302
    )
    response = client.get(week_url)
    tuesday = list(response.context["cards"])[1]
    assert tuesday["tasks"] == [task] and tuesday["url"] == day_url
    assert response.context["backlog"][0].scheduled_on is None
    assert "09:15" in response.content.decode() and "3D" in response.content.decode()
    edit = reverse("web:task-edit", args=[task.pk]) + "?from=day"
    assert (
        client.post(
            edit,
            {
                "title": "Стол",
                "skill": skill.pk,
                "scheduled_on": TUESDAY,
                "starts_at": "14:00",
                "ends_at": "15:00",
            },
        ).url
        == day_url
    )
    complete = reverse("web:task-action", args=[task.pk, "done"]) + "?from=day"
    assert client.post(complete).url == day_url
    profile = client.get(reverse("web:profile"))
    assert profile.context["nodes"][0].total == 1
    assert "Навыки и прокачка" in profile.content.decode()


def test_today_quick_completion_and_inline_task_fields(hero, client):
    client.force_login(hero.user)
    today = timezone.localdate()
    skill = create_skill(hero, "Монтаж")
    task = planner.create_task(hero, None, "Монтировать", 25, skill, scheduled_on=today)
    day_url = reverse("web:day") + "?date=" + today.isoformat()
    dashboard = reverse("web:hero")
    response = client.get(dashboard)
    assert response.context["today_pending"] == [task]
    assert reverse("web:day") + "#id_title" in response.content.decode()

    day = client.get(day_url).content.decode()
    assert '<details class="form-details">' in day
    edit_link = reverse("web:task-edit", args=[task.pk]) + "?from=day"
    assert f'href="{edit_link}"' in day
    invalid = client.post(day_url, {"title": "Интервал", "starts_at": "09:00"})
    assert '<details class="form-details" open>' in invalid.content.decode()
    assert "Для временного интервала" in invalid.content.decode()

    endpoint = reverse("web:task-action", args=[task.pk, "done"]) + "?from=home"
    response = client.post(endpoint, follow=True)
    assert response.redirect_chain == [(dashboard, 302)]
    assert response.context["today_done"] == 1
    assert not response.context["today_pending"]
    assert "Все задачи на сегодня выполнены." in response.content.decode()
    skill.refresh_from_db()
    assert skill.points == 1
    assert "Выполненные · 1" in client.get(day_url).content.decode()


def test_windows_require_two_times_and_a_date(hero):
    with pytest.raises(ValidationError, match="дату, начало и конец"):
        planner.create_task(hero, None, "Модель", 0, starts_at=time(10), ends_at=time(11))
    with pytest.raises(ValidationError, match="дату, начало и конец"):
        planner.create_task(hero, None, "Модель", 0, scheduled_on=MONDAY, starts_at=time(10))
    with pytest.raises(ValidationError, match="позже начала"):
        planner.create_task(
            hero, None, "Модель", 0, scheduled_on=MONDAY, starts_at=time(11), ends_at=time(10)
        )
    assert not hero.weeklyplan_set.exists()


def test_skill_bonus_is_idempotent_and_reverses_the_original_skill(hero):
    initial = create_skill(hero, "Python")
    new_skill = create_skill(hero, "SQL")
    task = planner.create_task(hero, None, "Задача", 30, initial, scheduled_on=MONDAY)
    planner.complete_task(hero, task)
    planner.complete_task(hero, task)
    planner.update_task(hero, task, skill=new_skill)
    initial.refresh_from_db()
    new_skill.refresh_from_db()
    assert initial.points == 1 and new_skill.points == 0
    planner.reopen_task(hero, task)
    planner.reopen_task(hero, task)
    initial.refresh_from_db()
    new_skill.refresh_from_db()
    assert initial.points == new_skill.points == 0
    planner.complete_task(hero, task)
    new_skill.refresh_from_db()
    assert new_skill.points == 1
    assert reconcile(hero) == []
    reversal = LedgerEntry.objects.get(task=task, kind="skill_points", reason="reversal")
    assert reversal.skill_id == initial.pk


def test_multiple_goal_trees_with_optional_deadlines_and_shared_step_reward(hero, client):
    client.force_login(hero.user)
    skill = create_skill(hero, "Геймдев")
    new_goal = reverse("web:goal-new")
    assert client.post(new_goal, {"title": "Игра", "due_on": TUESDAY}).status_code == 302
    assert client.post(new_goal, {"title": "Рисование"}).status_code == 302
    goal = Goal.objects.get(title="Игра")
    assert goal.due_on == TUESDAY and Goal.objects.get(title="Рисование").due_on is None
    assert (
        client.post(
            reverse("web:step-new", args=[goal.pk]),
            {
                "title": "Стол",
                "due_on": TUESDAY,
                "skill": skill.pk,
            },
        ).status_code
        == 302
    )
    step = GoalStep.objects.get()
    assert step.due_on == TUESDAY
    goals.set_step_done(hero, step, True)
    skill.refresh_from_db()
    assert skill.points == 1
    goals.set_step_done(hero, step, False)
    task = goals.schedule_step(hero, step, day=MONDAY, estimate_minutes=60)
    goals.set_step_done(hero, step, True)
    planner.complete_task(hero, task)
    sync_step_reward(hero, step)
    skill.refresh_from_db()
    assert skill.points == 1
    assert reconcile(hero) == []
