import secrets

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import register_hero
from apps.planner.services import approve_plan, complete_task, create_plan, create_task
from apps.skills.services import create_skill
from apps.timelog.services import log_time


class Command(BaseCommand):
    help = "Создать отдельного демогероя с занятиями, недельным планом и журналом."

    @transaction.atomic
    def handle(self, *args, **options):
        email = "demo@chronicles.example"
        if User.objects.filter(email=email).exists():
            self.stdout.write(f"Аккаунт {email} уже существует. Данные сохранены.")
            return
        password = secrets.token_urlsafe(16)
        hero = register_hero(email=email, password=password, hero_name="Летописец").hero
        root = create_skill(hero, "Программирование")
        skill = create_skill(hero, "Python", root)
        plan = create_plan(hero)
        first = create_task(hero, plan, "Написать тест", 30, skill)
        create_task(hero, plan, "Разобрать задачу", 60, skill)
        log_time(hero, skill, 60, timezone.localdate(), "Первое занятие", task=first)
        complete_task(hero, first)
        approve_plan(hero, plan)
        self.stdout.write(f"Демогерой создан. Почта: {email}\nПароль: {password}")
