from django.core.exceptions import ValidationError
from django.db import models


class LedgerQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Проводки журнала неизменяемы.")

    def delete(self):
        raise ValidationError("Проводки журнала неизменяемы.")

    def bulk_create(self, objs, **kwargs):
        if kwargs.get("update_conflicts"):
            raise ValidationError("Проводки журнала неизменяемы.")
        return super().bulk_create(objs, **kwargs)


class LedgerEntry(models.Model):
    task = models.ForeignKey("planner.Task", on_delete=models.PROTECT, null=True, blank=True)
    goal_step = models.ForeignKey(
        "planner.GoalStep", on_delete=models.PROTECT, null=True, blank=True
    )

    class Kind(models.TextChoices):
        XP = "xp", "Опыт"
        GOLD = "gold", "Золото"
        SKILL_POINTS = "skill_points", "Очки навыка"

    class Reason(models.TextChoices):
        TIME_LOGGED = "time_logged", "Учёт времени"
        TASK_DONE = "task_done", "Задача выполнена"
        ADJUSTMENT = "adjustment", "Корректировка"
        REVERSAL = "reversal", "Отмена"

    hero = models.ForeignKey("heroes.Hero", on_delete=models.PROTECT)
    kind = models.CharField(max_length=16, choices=Kind)
    amount = models.DecimalField(max_digits=16, decimal_places=4)
    skill = models.ForeignKey("skills.Skill", null=True, blank=True, on_delete=models.PROTECT)
    reason = models.CharField(max_length=16, choices=Reason)
    timelog = models.ForeignKey("timelog.TimeLog", null=True, blank=True, on_delete=models.PROTECT)
    reverses = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    objects = LedgerQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["timelog", "kind"],
                condition=models.Q(reason="time_logged"),
                name="one_reward_per_log_kind",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Проводки журнала неизменяемы.")
        kwargs["force_insert"] = True
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Проводки журнала неизменяемы.")
