from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.economy.models import LedgerEntry
from apps.heroes.models import Hero, Rank
from apps.skills.models import Skill

pytestmark = pytest.mark.django_db


def test_demo_and_reconciliation():
    output = StringIO()
    call_command("seed_demo", stdout=output)
    call_command("seed_demo", stdout=output)
    hero = Hero.objects.get()
    assert hero.gold == 15 and hero.xp == 10
    assert LedgerEntry.objects.count() == 5
    call_command("recalc_economy", stdout=output)
    assert "Расхождений нет" in output.getvalue()
    Hero.objects.update(gold=99, xp=999, rank=Rank.objects.get(order=2))
    Skill.objects.update(points=55)
    with pytest.raises(CommandError):
        call_command("recalc_economy", stdout=output)
    call_command("recalc_economy", fix=True, stdout=output)
    call_command("recalc_economy", stdout=output)
    hero.refresh_from_db()
    assert hero.gold == 15 and hero.xp == 10 and hero.rank.order == 1
    assert LedgerEntry.objects.count() == 5
