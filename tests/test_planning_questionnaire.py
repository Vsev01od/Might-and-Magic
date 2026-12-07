import pytest
from django.urls import reverse

from apps.accounts.services import register_hero
from apps.heroes.models import PlanningQuestionnaire


@pytest.mark.django_db
def test_questionnaire_can_be_edited_and_is_private(client):
    url = reverse("web:planning-questionnaire")
    assert client.get(url).status_code == 302
    first = register_hero(email="first@example.org", password="West-tower-321", hero_name="Маг")
    second = register_hero(email="second@example.org", password="West-tower-321", hero_name="Воин")
    client.force_login(first)
    assert url in client.get(reverse("web:profile")).content.decode()
    answers = {
        "desired_outcome": "Собрать портфолио",
        "priorities": "Закончить первый проект",
        "available_hours": "5.5",
        "schedule": "По будням после 19:00",
        "obstacles": "Трудно начать большую задачу",
    }
    assert client.post(url, answers).url == url
    assert client.get(url).context["form"]["obstacles"].value() == answers["obstacles"]
    response = client.post(url, {**answers, "available_hours": "-1"})
    assert "available_hours" in response.context["form"].errors
    assert float(PlanningQuestionnaire.objects.get(hero=first.hero).available_hours) == 5.5
    assert client.post(url, {**answers, "available_hours": "3"}).url == url
    assert PlanningQuestionnaire.objects.get(hero=first.hero).available_hours == 3

    client.force_login(second)
    assert client.get(url, {"hero": first.hero.pk}).context["form"]["obstacles"].value() in (
        "",
        None,
    )
    assert client.post(url, {**answers, "hero": first.hero.pk}).url == url
    assert PlanningQuestionnaire.objects.get(hero=second.hero).available_hours != 3
    assert PlanningQuestionnaire.objects.get(hero=first.hero).available_hours == 3
