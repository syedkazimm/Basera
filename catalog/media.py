"""Serves the uploaded plant photos out of the database (see catalog/storage.py)."""

import mimetypes

from django.http import Http404, HttpResponse
from django.views.decorators.http import require_safe

from .models import StoredFile

# A new upload gets a new address (see ListingForm.clean_image), so browsers may
# keep a photo for a week without asking again.
MAX_AGE = 60 * 60 * 24 * 7


@require_safe
def serve_media(request, path):
    # PostgreSQL refuses text containing a NUL byte, so answer 404 before asking.
    stored = None if "\x00" in path else StoredFile.objects.filter(name=path).first()
    if stored is None:
        raise Http404("No such file.")
    content_type = mimetypes.guess_type(stored.name)[0] or "application/octet-stream"
    response = HttpResponse(bytes(stored.content), content_type=content_type)
    response["Cache-Control"] = f"public, max-age={MAX_AGE}"
    # The same for everyone, so NoCacheWhenSignedInMiddleware leaves it cacheable.
    response.public_file = True
    return response
