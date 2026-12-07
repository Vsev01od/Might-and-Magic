import pytest
from django.urls import reverse

from apps.accounts.services import register_hero
from apps.planner.models import Task
from apps.skills.services import create_skill
from apps.timelog.services import start_timer


@pytest.mark.django_db
def test_home_guides_guest_and_hero_to_next_action(client):
    home = reverse("web:home")
    response = client.get(home)
    assert "Создать героя" in response.content.decode()
    assert reverse("web:register") in response.content.decode()

    user = register_hero(email="new@example.org", password="West-tower-321", hero_name="Маг")
    client.force_login(user)
    response = client.get(home, follow=True)
    assert response.redirect_chain == [(reverse("web:hero"), 302)]
    assert "Добавить первый навык" in response.content.decode()

    response = client.get(reverse("web:time"))
    assert "Сначала добавь навык" in response.content.decode()
    skill = create_skill(user.hero, "Python")
    assert "Записать занятие" in client.get(home, follow=True).content.decode()
    start_timer(user.hero, skill)
    assert "Открыть таймер" in client.get(home, follow=True).content.decode()


@pytest.mark.django_db
def test_plan_profile_dashboard_and_filtered_history(client):
    user = register_hero(email="web@example.org", password="West-tower-321", hero_name="Герой")
    client.force_login(user)
    assert (
        client.post(
            reverse("web:profile"), {"name": "Эльф", "goal_text": "Учусь", "weekly_hours_goal": 6}
        ).status_code
        == 302
    )
    page = reverse("web:plan")
    assert client.post(page, {"action": "create"}).status_code == 302
    client.post(page, {"action": "add", "title": "Урок", "estimate_minutes": 30})
    task = Task.objects.get()
    client.post(
        reverse("web:task-edit", args=[task.pk]), {"title": "Урок 2", "estimate_minutes": 90}
    )
    response = client.post(page, {"action": "approve"}, follow=True)
    assert "90 из 360" in response.content.decode() and "Утверждён" in response.content.decode()
    client.post(reverse("web:task-action", args=[task.pk, "done"]))
    assert len(client.get(reverse("web:history"), {"kind": "gold"}).context["page"]) == 1
    assert len(client.get(reverse("web:history"), {"kind": "xp"}).context["page"]) == 0
    start_timer(user.hero, create_skill(user.hero, "Навык"), task)
    response = client.get(reverse("web:hero"))
    assert response.context["timer"].task == task
    assert response.context["remaining"] == 100
    assert "Эльф" in response.content.decode()
