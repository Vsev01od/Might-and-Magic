import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.db import connection, connections
from django.urls import reverse
from django.utils import timezone

from apps.accounts.services import register_hero
from apps.economy.models import LedgerEntry
from apps.economy.services import sync_time_rewards
from apps.heroes.models import Hero
from apps.skills.models import Skill
from apps.skills.services import archive_skill, create_skill, delete_skill, rename_skill, skill_tree
from apps.timelog.models import ActiveTimer, TimeLog
from apps.timelog.services import cancel_timer, delete_time_log, log_time, start_timer, stop_timer

pytestmark = pytest.mark.django_db
DAY = date(2026, 12, 1)


@pytest.fixture
def hero():
    return register_hero(email="mage@example.org", password="West-tower-321", hero_name="Маг").hero


@pytest.fixture
def skill(hero):
    return create_skill(hero, "Python")


def balances(hero, skill):
    hero.refresh_from_db()
    skill.refresh_from_db()
    return hero.xp, hero.gold, skill.points


def test_hour_retry_and_exact_compensation(hero, skill, settings):
    token = uuid.uuid4()
    result = log_time(hero, skill, 60, DAY, request_id=token)
    repeat = log_time(hero, skill, 60, DAY, request_id=token)
    assert result.log == repeat.log
    with pytest.raises(ValidationError):
        log_time(hero, skill, 61, DAY, request_id=token)
    assert not sync_time_rewards(hero, result.log)
    assert balances(hero, skill) == (10, 5, 1)
    assert LedgerEntry.objects.count() == 3
    settings.XP_PER_HOUR = 42
    delete_time_log(hero, result.log)
    delete_time_log(hero, result.log)
    sync_time_rewards(hero, result.log)
    assert balances(hero, skill) == (0, 0, 0)
    assert LedgerEntry.objects.count() == 6
    for reversal in LedgerEntry.objects.filter(reason="reversal").select_related("reverses"):
        assert reversal.amount == -reversal.reverses.amount
        assert reversal.kind == reversal.reverses.kind


def test_fractional_minutes_and_tree_totals(hero, skill):
    child = create_skill(hero, "Django", skill)
    leaf = create_skill(hero, "ORM", child)
    log_time(hero, skill, 60, DAY)
    log_time(hero, leaf, Decimal("1.50"), DAY)
    assert balances(hero, leaf) == (Decimal("10.25"), Decimal("5.125"), Decimal("0.025"))
    root = skill_tree(hero)[0]
    assert root.total == Decimal("1.025")
    assert root.children[0].total == Decimal("0.025")
    assert root.skill.points == 1
    with pytest.raises(ValidationError):
        create_skill(hero, "Четвёртый", leaf)


def test_limits_rank_both_directions_and_freed_minutes(hero, skill):
    first = log_time(hero, skill, 480, DAY)
    second = log_time(hero, skill, 240, DAY)
    assert not first.rank_changed and second.rank_changed
    assert Hero.objects.get(pk=hero.pk).rank.name == "Гарпия"
    with pytest.raises(ValidationError):
        log_time(hero, skill, Decimal("0.01"), DAY)
    assert delete_time_log(hero, second.log)
    assert Hero.objects.get(pk=hero.pk).rank.name == "Троглодит"
    log_time(hero, skill, 240, DAY)
    assert balances(hero, skill) == (120, 60, 12)


@pytest.mark.parametrize("minutes", [0, -1, 481, Decimal("0.001")])
def test_invalid_duration_leaves_no_rows(hero, skill, minutes):
    with pytest.raises(ValidationError):
        log_time(hero, skill, minutes, DAY)
    assert not TimeLog.objects.exists()
    assert not LedgerEntry.objects.exists()


def test_failure_rolls_back_log_ledger_and_balances(hero, skill):
    with patch("apps.economy.services.rank_for_xp", side_effect=RuntimeError("test")):
        with pytest.raises(RuntimeError):
            log_time(hero, skill, 60, DAY)
    assert not TimeLog.objects.exists()
    assert not LedgerEntry.objects.exists()
    assert balances(hero, skill) == (0, 0, 0)


def test_skill_lifecycle_and_history(hero, skill):
    with pytest.raises(ValidationError):
        create_skill(hero, skill.name)
    child = create_skill(hero, "Django", skill)
    other = create_skill(hero, "SQL", skill)
    with pytest.raises(ValidationError):
        rename_skill(hero, other, "Django")
    delete_skill(hero, other)
    child = rename_skill(hero, child, "Фреймворк")
    assert child.name == "Фреймворк"
    timer = start_timer(hero, child)
    with pytest.raises(ValidationError):
        archive_skill(hero, skill)
    cancel_timer(hero, timer_id=timer.pk)
    entry = log_time(hero, child, 60, DAY)
    delete_time_log(hero, entry.log)
    with pytest.raises(ValidationError):
        delete_skill(hero, child)
    archive_skill(hero, skill)
    assert Skill.objects.filter(hero=hero, is_archived=True).count() == 2
    with pytest.raises(ValidationError):
        log_time(hero, child, 5, DAY)


def test_timer_uniqueness_cap_and_stale_stop(hero, skill):
    end = timezone.now()
    with patch("apps.timelog.services.timezone.now", return_value=end - timedelta(hours=12)):
        timer = start_timer(hero, skill)
    with pytest.raises(ValidationError):
        start_timer(hero, skill)
    with patch("apps.timelog.services.timezone.now", return_value=end):
        result = stop_timer(hero, timer_id=timer.pk)
    assert result.log.minutes == 480
    assert result.log.source == "timer"
    assert result.log.started_at == timer.started_at
    assert result.log.ended_at == end
    assert balances(hero, skill) == (80, 40, 8)
    current = start_timer(hero, skill)
    with pytest.raises(ValidationError):
        stop_timer(hero, timer_id=timer.pk)
    assert ActiveTimer.objects.get(hero=hero) == current


def test_timer_daily_limit_preserves_active_timer(hero, skill):
    day = timezone.localdate()
    log_time(hero, skill, 480, day)
    log_time(hero, skill, 240, day)
    with patch(
        "apps.timelog.services.timezone.now", return_value=timezone.now() - timedelta(minutes=1)
    ):
        timer = start_timer(hero, skill)
    with pytest.raises(ValidationError):
        stop_timer(hero)
    assert ActiveTimer.objects.filter(pk=timer.pk).exists()
    cancel_timer(hero, timer_id=timer.pk)
    assert not ActiveTimer.objects.exists()


def test_ledger_is_immutable(hero, skill):
    log_time(hero, skill, 10, DAY)
    entry = LedgerEntry.objects.first()
    entry.amount = 0
    with pytest.raises(ValidationError):
        entry.save()
    with pytest.raises(ValidationError):
        entry.delete()
    with pytest.raises(ValidationError):
        LedgerEntry.objects.update(amount=0)
    with pytest.raises(ValidationError):
        LedgerEntry.objects.all().delete()


def test_foreign_data_hidden_in_web_and_services(hero, skill, client):
    guest = register_hero(email="two@example.org", password="East-tower-321", hero_name="Бард")
    log = log_time(hero, skill, 15, DAY).log
    with pytest.raises(ValidationError):
        create_skill(guest.hero, "Копия", skill)
    with pytest.raises(ValidationError):
        start_timer(guest.hero, skill)
    with pytest.raises(ValidationError):
        delete_time_log(guest.hero, log)
    client.force_login(guest)
    assert client.post(reverse("web:remove-log", args=[log.pk])).status_code == 404
    assert client.post(reverse("web:skill-action", args=[skill.pk, "archive"])).status_code == 404
    assert skill.name not in client.get(reverse("web:time")).content.decode()


def test_web_create_log_cancel(hero, client):
    client.force_login(hero.user)
    skills_url = reverse("web:skills")
    assert client.post(skills_url, {"name": "Алхимия"}).status_code == 302
    skill = Skill.objects.get(hero=hero)
    assert skill.name in client.get(skills_url).content.decode()
    url = reverse("web:time")
    form = client.get(url).context["form"]
    response = client.post(
        url,
        {
            "action": "log",
            "skill": skill.pk,
            "minutes": "60",
            "logged_on": DAY.isoformat(),
            "request_id": str(form["request_id"].value()),
        },
        follow=True,
    )
    assert "Учёт времени" in response.content.decode()
    assert balances(hero, skill) == (10, 5, 1)
    log = TimeLog.objects.get(hero=hero)
    client.post(reverse("web:remove-log", args=[log.pk]))
    assert balances(hero, skill) == (0, 0, 0)


def test_web_timer_start_refresh_stop(hero, skill, client):
    client.force_login(hero.user)
    url = reverse("web:time")
    started = timezone.now() - timedelta(minutes=1)
    with patch("apps.timelog.services.timezone.now", return_value=started):
        response = client.post(url, {"action": "start", "skill": skill.pk}, follow=True)
    assert "Остановить и записать" in response.content.decode()
    timer = client.get(url).context["timer"]
    with patch("apps.timelog.services.timezone.now", return_value=started + timedelta(minutes=1)):
        response = client.post(reverse("web:finish-timer", args=[timer.pk, "stop"]), follow=True)
    assert response.context["timer"] is None
    log = response.context["logs"][0]
    assert log.source == TimeLog.Source.TIMER
    assert log.minutes == 1
    assert LedgerEntry.objects.filter(timelog=log).count() == 3


@pytest.mark.django_db(transaction=True)
def test_concurrent_daily_limit_on_postgresql(hero, skill):
    if connection.vendor != "postgresql":
        pytest.skip("Блокировка строк проверяется на PostgreSQL")
    gate = Barrier(2)

    def worker():
        try:
            gate.wait(timeout=10)
            log_time(hero, skill, 480, DAY)
            return True
        except ValidationError:
            return False
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))
    assert sorted(results) == [False, True]
    assert balances(hero, skill) == (80, 40, 8)
