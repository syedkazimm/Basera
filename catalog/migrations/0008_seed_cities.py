"""Adds the city list to databases that already have the five zones.

A new, empty database gets its cities from `manage.py seed_catalog` instead
(it creates the zones first). Cities already there are left alone.
"""

from django.db import migrations


def add_cities(apps, schema_editor):
    from catalog.seed_data import CITIES, REGIONS

    Region = apps.get_model("catalog", "Region")
    City = apps.get_model("catalog", "City")
    for code, cities in CITIES.items():
        region = Region.objects.filter(name__iexact=REGIONS[code][0]).first()
        if region is None:
            continue
        for rank, (name, province) in enumerate(cities, start=1):
            if not City.objects.filter(name__iexact=name).exists():
                City.objects.create(name=name, province=province, region=region, rank=rank)


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0007_city"),
    ]

    operations = [
        migrations.RunPython(add_cities, migrations.RunPython.noop),
    ]
