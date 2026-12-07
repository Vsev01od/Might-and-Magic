from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="Rank",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("order", models.PositiveSmallIntegerField(unique=True)),
                ("slug", models.SlugField(unique=True)),
                ("name", models.CharField(max_length=60)),
                ("min_xp", models.DecimalField(decimal_places=4, max_digits=16, unique=True)),
                ("description", models.TextField(blank=True)),
            ],
            options={"ordering": ["order"]},
        ),
        migrations.CreateModel(
            name="Hero",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("name", models.CharField(max_length=60, verbose_name="Имя героя")),
                ("xp", models.DecimalField(decimal_places=4, default=0, max_digits=16)),
                ("gold", models.DecimalField(decimal_places=4, default=0, max_digits=16)),
                ("goal_text", models.TextField(blank=True)),
                ("weekly_hours_goal", models.PositiveSmallIntegerField(default=10)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("rank", models.ForeignKey(on_delete=models.PROTECT, to="heroes.rank")),
                (
                    "user",
                    models.OneToOneField(on_delete=models.CASCADE, to=settings.AUTH_USER_MODEL),
                ),
            ],
        ),
    ]
