from django.db import models


class TimeLog(models.Model):
    task = models.ForeignKey("planner.Task", on_delete=models.PROTECT, null=True, blank=True)

    class Source(models.TextChoices):
        MANUAL = "manual", "Вручную"
        TIMER = "timer", "Таймер"

    hero = models.ForeignKey("heroes.Hero", on_delete=models.PROTECT)
    skill = models.ForeignKey("skills.Skill", on_delete=models.PROTECT)
    minutes = models.DecimalField(max_digits=7, decimal_places=2)
    logged_on = models.DateField()
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    note = models.TextField(blank=True)
    source = models.CharField(max_length=8, choices=Source, default=Source.MANUAL)
    request_id = models.UUIDField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["hero", "request_id"], name="time_request_per_hero"),
            models.CheckConstraint(condition=models.Q(minutes__gt=0), name="time_positive_minutes"),
        ]
        indexes = [models.Index(fields=["hero", "logged_on"], name="time_hero_day")]


class ActiveTimer(models.Model):
    task = models.ForeignKey("planner.Task", on_delete=models.PROTECT, null=True, blank=True)
    hero = models.OneToOneField("heroes.Hero", on_delete=models.CASCADE)
    skill = models.ForeignKey("skills.Skill", on_delete=models.PROTECT)
    started_at = models.DateTimeField()
