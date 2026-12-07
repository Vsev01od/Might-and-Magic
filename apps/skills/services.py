from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError

from apps.heroes.services import lock_hero
from apps.timelog.models import ActiveTimer

from .models import Skill


def owned_skill(hero, skill, *, active=False):
    try:
        result = Skill.objects.get(hero=hero, pk=skill.pk)
    except Skill.DoesNotExist as error:
        raise ValidationError("Навык недоступен.") from error
    if active and result.is_archived:
        raise ValidationError("Этот навык в архиве.")
    return result


def _name(hero, parent_id, name, *, exclude=None):
    name = Skill._meta.get_field("name").clean(name.strip(), None)
    siblings = Skill.objects.filter(hero=hero, parent_id=parent_id, name=name)
    if siblings.exclude(pk=exclude).exists():
        raise ValidationError("В этой ветке уже есть навык с таким именем.")
    return name


@transaction.atomic
def create_skill(hero, name, parent=None, *, color=""):
    hero = lock_hero(hero)
    if parent is not None:
        parent = owned_skill(hero, parent, active=True)
        if parent.parent_id and parent.parent.parent_id:
            raise ValidationError("В дереве может быть не более трёх уровней.")
    name = _name(hero, parent.pk if parent else None, name)
    color = Skill._meta.get_field("color").clean(color, None)
    return Skill.objects.create(hero=hero, parent=parent, name=name, color=color)


@transaction.atomic
def rename_skill(hero, skill, name, *, color=None):
    hero = lock_hero(hero)
    skill = owned_skill(hero, skill)
    skill.name = _name(hero, skill.parent_id, name, exclude=skill.pk)
    fields = ["name"]
    if color is not None:
        skill.color = Skill._meta.get_field("color").clean(color, skill)
        fields.append("color")
    skill.save(update_fields=fields)
    return skill


@transaction.atomic
def archive_skill(hero, skill):
    hero = lock_hero(hero)
    skill = owned_skill(hero, skill)
    branch = Skill.objects.filter(hero=hero).filter(
        Q(pk=skill.pk) | Q(parent=skill) | Q(parent__parent=skill)
    )
    if ActiveTimer.objects.filter(hero=hero, skill__in=branch).exists():
        raise ValidationError("Сначала остановите таймер в этой ветке.")
    branch.update(is_archived=True)


@transaction.atomic
def delete_skill(hero, skill):
    hero = lock_hero(hero)
    skill = owned_skill(hero, skill)
    try:
        skill.delete()
    except ProtectedError as error:
        raise ValidationError(
            "У навыка есть история, поднавыки или таймер. Доступен архив."
        ) from error


@dataclass
class SkillNode:
    skill: Skill
    total: Decimal
    children: list


def skill_tree(hero):
    children = defaultdict(list)
    for skill in Skill.objects.filter(hero=hero).order_by("name", "pk"):
        children[skill.parent_id].append(skill)

    def build(parent_id):
        nodes = []
        for skill in children[parent_id]:
            branch = build(skill.pk)
            total = sum((node.total for node in branch), start=skill.points)
            nodes.append(SkillNode(skill, total, branch))
        return nodes

    return build(None)


def skill_color(skill_id, color):
    return color or Skill.Color.values[(skill_id - 1) % len(Skill.Color.values)]
