from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("planner", "0002_task_scheduled_on_goal_goalstep_task_goal_step_and_more"),
        ("skills", "0002_skill_color"),
    ]

    operations = [
        migrations.AddField(
            model_name="goal",
            name="due_on",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="goalstep",
            name="due_on",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="task",
            name="ends_at",
            field=models.TimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="task",
            name="starts_at",
            field=models.TimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="task",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("ends_at__isnull", True), ("starts_at__isnull", True)),
                    models.Q(
                        ("ends_at__isnull", False),
                        ("scheduled_on__isnull", False),
                        ("starts_at__isnull", False),
                        ("starts_at__lt", models.F("ends_at")),
                    ),
                    _connector="OR",
                ),
                name="task_time_window_valid",
            ),
        ),
    ]
