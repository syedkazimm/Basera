"""Keeps uploaded files (plant photos) in the database.

The live host wipes its disk on every restart and deploy, so a photo saved as a
file there was lost. This storage backend (STORAGES["default"] in settings.py)
saves it as a StoredFile row instead. `ImageField` works as before; the photo is
served back at /media/<name> by catalog.media.serve_media.
"""

from urllib.parse import quote

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


def _files():
    # Imported here: storage classes can be loaded before the models are ready.
    from .models import StoredFile

    return StoredFile.objects


@deconstructible
class DatabaseStorage(Storage):
    def _open(self, name, mode="rb"):
        content = _files().filter(name=name).values_list("content", flat=True).first()
        if content is None:
            raise FileNotFoundError(name)
        return ContentFile(bytes(content), name=name)

    def _save(self, name, content):
        content.seek(0)
        data = content.read()
        _files().create(name=name, content=data, size=len(data))
        return name

    def exists(self, name):
        return _files().filter(name=name).exists()

    def delete(self, name):
        _files().filter(name=name).delete()

    def size(self, name):
        size = _files().filter(name=name).values_list("size", flat=True).first()
        if size is None:
            raise FileNotFoundError(name)
        return size

    def url(self, name):
        return "/" + settings.MEDIA_URL.strip("/") + "/" + quote(name)
