from django.conf import settings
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
