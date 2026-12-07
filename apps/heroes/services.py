from decimal import Decimal

from django.db import transaction

from .models import Hero, PlanningQuestionnaire, Rank


def lock_hero(hero: Hero) -> Hero:
    """Вызывать внутри atomic до чтения лимитов и изменения данных героя."""
    return Hero.objects.select_for_update().get(pk=hero.pk)


def rank_for_xp(xp: Decimal) -> Rank:
    return Rank.objects.filter(min_xp__lte=xp).latest("min_xp")


@transaction.atomic
def update_profile(hero, **fields):
    hero = lock_hero(hero)
    for name in ("name", "goal_text", "weekly_hours_goal"):
        if name in fields:
            value = fields[name].strip() if name == "name" else fields[name]
            setattr(hero, name, Hero._meta.get_field(name).clean(value, hero))
    hero.save(update_fields=["name", "goal_text", "weekly_hours_goal"])
    return hero


def save_planning_questionnaire(hero, answers):
    questionnaire, _ = PlanningQuestionnaire.objects.update_or_create(hero=hero, defaults=answers)
    return questionnaire
