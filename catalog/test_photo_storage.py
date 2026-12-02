"""Plant photos are kept in the database, so a restart can't lose them."""

import tempfile
from importlib import import_module
from pathlib import Path

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings

from .models import PlantSpecies, StoredFile
from .storage import DatabaseStorage


class DatabaseStorageTests(TestCase):
    def test_saved_files_come_back_unchanged(self):
        self.assertIsInstance(default_storage, DatabaseStorage)
        name = default_storage.save("species/a b.jpg", ContentFile(b"leaf"))
        self.assertEqual(StoredFile.objects.get(name=name).size, 4)
        self.assertEqual(default_storage.size(name), 4)
        with default_storage.open(name) as fh:
            self.assertEqual(fh.read(), b"leaf")
        self.assertEqual(default_storage.url("species/a b.jpg"), "/media/species/a%20b.jpg")

    def test_a_second_file_with_the_same_name_does_not_overwrite_the_first(self):
        first = default_storage.save("species/a.jpg", ContentFile(b"one"))
        second = default_storage.save("species/a.jpg", ContentFile(b"two"))
        self.assertNotEqual(first, second)
        self.assertEqual(default_storage.open(first).read(), b"one")

    def test_missing_files(self):
        self.assertFalse(default_storage.exists("species/none.jpg"))
        with self.assertRaises(FileNotFoundError):
            default_storage.open("species/none.jpg")
        with self.assertRaises(FileNotFoundError):
            default_storage.size("species/none.jpg")
        self.assertEqual(self.client.get("/media/species/none.jpg").status_code, 404)

    def test_the_migration_copies_photos_saved_as_files(self):
        migration = import_module("catalog.migrations.0010_copy_media_files_into_database")
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            (Path(media) / "species").mkdir()
            (Path(media) / "species" / "old.jpg").write_bytes(b"old photo")
            seller = get_user_model().objects.create_user(
                "files@basera.test", "x", full_name="Files", role="SELLER")
            for common, image in (("Here", "species/old.jpg"), ("Gone", "species/lost.jpg")):
                PlantSpecies.objects.create(
                    seller=seller, common_name=common, scientific_name=common, price=1, image=image,
                    light_need="Full sun", water_need="Low", suitable_soils="Loamy", setting="BOTH",
                )
            migration.copy_files(apps, None)
            migration.copy_files(apps, None)  # running it again changes nothing
        self.assertEqual(list(StoredFile.objects.values_list("name", flat=True)), ["species/old.jpg"])
        self.assertEqual(default_storage.open("species/old.jpg").read(), b"old photo")
