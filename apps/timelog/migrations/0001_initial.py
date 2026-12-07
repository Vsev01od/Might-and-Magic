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
            name="ActiveTimer",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("started_at", models.DateTimeField()),
                (
                    "hero",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE, to="heroes.hero"
                    ),
                ),
                (
                    "skill",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, to="skills.skill"
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="TimeLog",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("minutes", models.DecimalField(decimal_places=2, max_digits=7)),
                ("logged_on", models.DateField()),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("ended_at", models.DateTimeField(blank=True, null=True)),
                ("note", models.TextField(blank=True)),
                (
                    "source",
                    models.CharField(
                        choices=[("manual", "Вручную"), ("timer", "Таймер")],
                        default="manual",
                        max_length=8,
                    ),
                ),
                ("request_id", models.UUIDField(blank=True, null=True)),
                ("cancelled_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "hero",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, to="heroes.hero"
                    ),
                ),
                (
                    "skill",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, to="skills.skill"
                    ),
                ),
            ],
            options={
                "indexes": [models.Index(fields=["hero", "logged_on"], name="time_hero_day")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("hero", "request_id"), name="time_request_per_hero"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("minutes__gt", 0)), name="time_positive_minutes"
                    ),
                ],
            },
        ),
    ]
