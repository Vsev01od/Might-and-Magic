import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("planner", "0001_initial"),
        ("timelog", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="activetimer",
            name="task",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                to="planner.task",
            ),
        ),
        migrations.AddField(
            model_name="timelog",
            name="task",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                to="planner.task",
            ),
        ),
    ]
