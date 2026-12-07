from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("skills", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="skill",
            name="color",
            field=models.CharField(
                blank=True,
                choices=[
                    ("forest", "Зелёный"),
                    ("ocean", "Синий"),
                    ("violet", "Фиолетовый"),
                    ("amber", "Янтарный"),
                    ("rose", "Розовый"),
                    ("teal", "Бирюзовый"),
                    ("clay", "Терракотовый"),
                    ("slate", "Серо-синий"),
                ],
                default="",
                max_length=8,
            ),
        ),
    ]
