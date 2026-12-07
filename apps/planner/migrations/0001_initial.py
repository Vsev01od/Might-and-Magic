import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("heroes", "0002_seed_ranks"),
        ("skills", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="WeeklyPlan",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("week_start", models.DateField()),
                (
                    "status",
                    models.CharField(
                        choices=[("draft", "Черновик"), ("approved", "Утверждён")],
                        default="draft",
                        max_length=8,
                    ),
                ),
                (
                    "created_by",
                    models.CharField(
                        choices=[("user", "Пользователь"), ("ai", "ИИ")],
                        default="user",
                        max_length=4,
                    ),
                ),
                (
                    "hero",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, to="heroes.hero"
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="Task",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("title", models.CharField(max_length=160)),
                ("estimate_minutes", models.PositiveIntegerField()),
                (
                    "status",
                    models.CharField(
                        choices=[("todo", "В плане"), ("done", "Выполнена")],
                        default="todo",
                        max_length=4,
                    ),
                ),
                ("done_at", models.DateTimeField(blank=True, null=True)),
                (
                    "created_by",
                    models.CharField(
                        choices=[("user", "Пользователь"), ("ai", "ИИ")],
                        default="user",
                        max_length=4,
                    ),
                ),
                ("removed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "skill",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        to="skills.skill",
                    ),
                ),
                (
                    "plan",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="tasks",
                        to="planner.weeklyplan",
                    ),
                ),
            ],
        ),
        migrations.AddConstraint(
            model_name="weeklyplan",
            constraint=models.UniqueConstraint(fields=("hero", "week_start"), name="one_hero_week"),
        ),
    ]
