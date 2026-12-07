import json
from pathlib import Path

from django.db import migrations


def seed_ranks(apps, schema_editor):
    ranks = apps.get_model("heroes", "Rank").objects.using(schema_editor.connection.alias)
    fixture = Path(__file__).resolve().parent.parent / "fixtures" / "ranks_v1.json"
    for row in json.loads(fixture.read_text(encoding="utf-8")):
        fields = row["fields"]
        ranks.update_or_create(order=fields["order"], defaults=fields)


class Migration(migrations.Migration):
    dependencies = [("heroes", "0001_initial")]
    operations = [migrations.RunPython(seed_ranks, reverse_code=migrations.RunPython.noop)]
