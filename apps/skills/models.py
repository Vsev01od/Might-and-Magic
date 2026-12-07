from django.db import models


class Skill(models.Model):
    class Color(models.TextChoices):
        FOREST = "forest", "Зелёный"
        OCEAN = "ocean", "Синий"
        VIOLET = "violet", "Фиолетовый"
        AMBER = "amber", "Янтарный"
        ROSE = "rose", "Розовый"
        TEAL = "teal", "Бирюзовый"
        CLAY = "clay", "Терракотовый"
        SLATE = "slate", "Серо-синий"

    hero = models.ForeignKey("heroes.Hero", on_delete=models.CASCADE)
    parent = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True)
    name = models.CharField(max_length=60)
    points = models.DecimalField(max_digits=16, decimal_places=4, default=0)
    color = models.CharField(max_length=8, choices=Color, default="", blank=True)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["hero", "parent", "name"], name="skill_sibling_name"),
            models.UniqueConstraint(
                fields=["hero", "name"], condition=models.Q(parent=None), name="skill_root_name"
            ),
        ]

    def __str__(self):
        return self.name
