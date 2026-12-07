import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("heroes", "0002_seed_ranks"),
    ]

    operations = [
        migrations.CreateModel(
            name="LedgerEntry",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("xp", "Опыт"),
                            ("gold", "Золото"),
                            ("skill_points", "Очки навыка"),
                        ],
                        max_length=16,
                    ),
                ),
                ("amount", models.DecimalField(decimal_places=4, max_digits=16)),
                (
                    "reason",
                    models.CharField(
                        choices=[
                            ("time_logged", "Учёт времени"),
                            ("task_done", "Задача выполнена"),
                            ("adjustment", "Корректировка"),
                            ("reversal", "Отмена"),
                        ],
                        max_length=16,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "hero",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, to="heroes.hero"
                    ),
                ),
                (
                    "reverses",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        to="economy.ledgerentry",
                    ),
                ),
            ],
        ),
    ]
