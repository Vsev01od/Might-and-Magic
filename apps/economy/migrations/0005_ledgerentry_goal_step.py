import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("economy", "0004_ledgerentry_task"),
        ("planner", "0002_task_scheduled_on_goal_goalstep_task_goal_step_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="ledgerentry",
            name="goal_step",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                to="planner.goalstep",
            ),
        ),
    ]
