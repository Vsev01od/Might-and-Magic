from django.db import models


class Creator(models.TextChoices):
    USER = "user", "Пользователь"
    AI = "ai", "ИИ"


class WeeklyPlan(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Черновик"
        APPROVED = "approved", "Утверждён"

    hero = models.ForeignKey("heroes.Hero", on_delete=models.CASCADE)
    week_start = models.DateField()
    status = models.CharField(max_length=8, choices=Status, default=Status.DRAFT)
    created_by = models.CharField(max_length=4, choices=Creator, default=Creator.USER)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["hero", "week_start"], name="one_hero_week")]


class Goal(models.Model):
    hero = models.ForeignKey("heroes.Hero", on_delete=models.CASCADE)
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    due_on = models.DateField(null=True, blank=True)
    skills = models.ManyToManyField("skills.Skill", blank=True)


class GoalStep(models.Model):
    goal = models.ForeignKey(Goal, on_delete=models.CASCADE, related_name="steps")
    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="children"
    )
    skill = models.ForeignKey("skills.Skill", on_delete=models.SET_NULL, null=True, blank=True)
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    position = models.PositiveIntegerField(default=0)
    due_on = models.DateField(null=True, blank=True)
    done_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.title


class Task(models.Model):
    class Status(models.TextChoices):
        TODO = "todo", "В плане"
        DONE = "done", "Выполнена"

    plan = models.ForeignKey(WeeklyPlan, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=160)
    skill = models.ForeignKey("skills.Skill", on_delete=models.PROTECT, null=True, blank=True)
    estimate_minutes = models.PositiveIntegerField()
    status = models.CharField(max_length=4, choices=Status, default=Status.TODO)
    done_at = models.DateTimeField(null=True, blank=True)
    created_by = models.CharField(max_length=4, choices=Creator, default=Creator.USER)
    removed_at = models.DateTimeField(null=True, blank=True)
    scheduled_on = models.DateField(null=True, blank=True, db_index=True)
    starts_at = models.TimeField(null=True, blank=True)
    ends_at = models.TimeField(null=True, blank=True)
    goal_step = models.ForeignKey(GoalStep, on_delete=models.PROTECT, null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(starts_at__isnull=True, ends_at__isnull=True)
                    | models.Q(
                        scheduled_on__isnull=False,
                        starts_at__isnull=False,
                        ends_at__isnull=False,
                        starts_at__lt=models.F("ends_at"),
                    )
                ),
                name="task_time_window_valid",
            ),
            models.UniqueConstraint(
                fields=["goal_step"],
                condition=models.Q(goal_step__isnull=False, removed_at__isnull=True),
                name="one_scheduled_task_per_step",
            ),
        ]

    def __str__(self):
        return self.title
