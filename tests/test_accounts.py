from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.services import register_hero
from apps.heroes.models import Hero, Rank
from apps.heroes.services import rank_for_xp

pytestmark = pytest.mark.django_db
PASSWORD = "Map-room-raven-25"


def test_registration_login_and_logout(client):
    registration = {"email": "Scout@Example.org", "hero_name": "Следопыт", "password": PASSWORD}
    response = client.post(reverse("web:register"), registration, follow=True)
    assert response.redirect_chain == [(reverse("web:hero"), 302)]
    assert response.status_code == 200
    hero = response.context["hero"]
    assert hero.name == "Следопыт"
    assert "Троглодит" in response.content.decode()
    assert hero.xp == hero.gold == 0
    assert hero.weekly_hours_goal == 10
    assert hero.user.email == "scout@example.org"
    assert hero.user.check_password(PASSWORD)

    assert client.get(reverse("web:logout")).status_code == 405
    assert client.post(reverse("web:logout")).url == reverse("web:login")
    assert client.get(reverse("web:hero")).url.startswith(reverse("web:login") + "?next=")
    login = client.post(
        reverse("web:login"), {"username": "SCOUT@example.org", "password": PASSWORD}
    )
    assert login.url == reverse("web:hero")
    assert client.get(login.url).context["hero"] == hero


def test_duplicate_email_is_a_field_error(client):
    register_hero(email="scout@example.org", password=PASSWORD, hero_name="Первый")
    response = client.post(
        reverse("web:register"),
        {"email": "SCOUT@example.org", "hero_name": "Второй", "password": PASSWORD},
    )
    assert response.status_code == 200
    assert "email" in response.context["form"].errors
    assert User.objects.count() == Hero.objects.count() == 1
    assert not response.wsgi_request.user.is_authenticated


@pytest.mark.parametrize(
    ("field", "value"),
    [("password", "123"), ("hero_name", " "), ("hero_name", "я" * 61), ("email", "ошибка")],
)
def test_service_rejects_invalid_input(field, value):
    data = {"email": "scout@example.org", "password": PASSWORD, "hero_name": "Герой"}
    data[field] = value
    with pytest.raises(ValidationError) as caught:
        register_hero(**data)
    assert field in caught.value.message_dict
    assert not User.objects.exists()
    assert not Hero.objects.exists()


def test_failed_hero_creation_rolls_back_user():
    with patch("apps.accounts.services.rank_for_xp", side_effect=Rank.DoesNotExist):
        with pytest.raises(Rank.DoesNotExist):
            register_hero(email="scout@example.org", password=PASSWORD, hero_name="Следопыт")
    assert not User.objects.exists()


def test_hero_page_is_scoped_to_session(client):
    first = register_hero(email="one@example.org", password=PASSWORD, hero_name="Первый")
    second = register_hero(email="two@example.org", password=PASSWORD, hero_name="Второй")
    client.force_login(second)
    response = client.get(reverse("web:hero"), {"user": first.pk, "hero": first.hero.pk})
    assert response.context["hero"] == second.hero
    assert first.hero.name not in response.content.decode()


def test_login_rejects_wrong_password(client):
    register_hero(email="one@example.org", password=PASSWORD, hero_name="Герой")
    response = client.post(reverse("web:login"), {"username": "one@example.org", "password": "no"})
    assert response.context["form"].non_field_errors()
    assert not response.wsgi_request.user.is_authenticated


def test_rank_thresholds_from_fixture():
    thresholds = [0, 100, 300, 700, 1300, 2200, 3500, 5200, 7500, 10000]
    assert list(Rank.objects.values_list("min_xp", flat=True)) == thresholds
    assert rank_for_xp(Decimal("99.9999")).name == "Троглодит"
    assert rank_for_xp(Decimal("100")).name == "Гарпия"
    assert rank_for_xp(Decimal("10000")).name == "Чёрный дракон"
