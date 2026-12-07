from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Rank(models.Model):
    order = models.PositiveSmallIntegerField(unique=True)
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=60)
    min_xp = models.DecimalField(max_digits=16, decimal_places=4, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.name


class Hero(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField("Имя героя", max_length=60)
    rank = models.ForeignKey(Rank, on_delete=models.PROTECT)
    xp = models.DecimalField(max_digits=16, decimal_places=4, default=0)
    gold = models.DecimalField(max_digits=16, decimal_places=4, default=0)
    goal_text = models.TextField(blank=True)
    weekly_hours_goal = models.PositiveSmallIntegerField(default=10)
    created_at = models.DateTimeField(auto_now_add=True)


class PlanningQuestionnaire(models.Model):
    hero = models.OneToOneField(Hero, on_delete=models.CASCADE)
    desired_outcome = models.CharField("К какому результату вы хотите прийти?", max_length=1000)
    priorities = models.CharField("Что важнее всего сделать на ближайшей неделе?", max_length=1000)
    available_hours = models.DecimalField(
        "Сколько часов вы реально готовы выделить на неделю?",
        max_digits=4,
        decimal_places=1,
        validators=[MinValueValidator(0), MaxValueValidator(168)],
    )
    schedule = models.CharField("В какие дни и часы вам удобно работать?", max_length=1000)
    commitments = models.CharField(
        "Какие обязательства, дедлайны и дни отдыха надо учесть?", max_length=1000, blank=True
    )
    strengths = models.CharField(
        "Что у вас хорошо получается и какие ресурсы уже есть?", max_length=1000, blank=True
    )
    obstacles = models.CharField(
        "Что даётся сложнее и что обычно мешает выполнять планы?", max_length=1000, blank=True
    )
    preferences = models.CharField(
        "Как вам удобнее работать и какой темп вам подходит?", max_length=1000, blank=True
    )
