from django.db import migrations

ITEMS = [
    ("liquids-bag", ["liquids", "carry-on"]),
    ("passport", ["international"]),
    ("medication", ["medical", "carry-on"]),
    ("laptop-out", ["electronics", "carry-on"]),
    ("checked-bag-labels", ["checked-bag"]),
]


def seed(apps, schema_editor):
    item = apps.get_model("recommendations", "CatalogItem")
    for key, tags in ITEMS:
        item.objects.update_or_create(key=key, defaults={"tags": tags})


class Migration(migrations.Migration):
    dependencies = [("recommendations", "0002_catalogitem")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
