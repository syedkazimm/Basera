"""Copies photos saved as files under MEDIA_ROOT into the database.

Photos moved from the media/ folder to the StoredFile table. This keeps the ones
already on a computer; where the files are gone (a wiped host disk) there is
nothing to copy, and seed_catalog puts the starter photos back.
"""

from pathlib import Path

from django.conf import settings
from django.db import migrations


def copy_files(apps, schema_editor):
    PlantSpecies = apps.get_model("catalog", "PlantSpecies")
    StoredFile = apps.get_model("catalog", "StoredFile")
    root = Path(settings.MEDIA_ROOT)
    for name in PlantSpecies.objects.exclude(image="").values_list("image", flat=True).distinct():
        path = root / name
        if path.is_file() and not StoredFile.objects.filter(name=name).exists():
            data = path.read_bytes()
            StoredFile.objects.create(name=name, content=data, size=len(data))


class Migration(migrations.Migration):
    dependencies = [("catalog", "0009_storedfile")]

    # Undoing leaves the rows: the files in media/ were never removed.
    operations = [migrations.RunPython(copy_files, migrations.RunPython.noop)]
