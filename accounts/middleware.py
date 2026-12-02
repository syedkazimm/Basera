"""Keep signed-in pages out of the browser's cache.

Without this, after "Log out" the browser's Back button showed the last
signed-in page from its cache, so it looked as if you were still logged in
(the server had really logged you out: any click went to the log in page).

Every response built for a signed-in user is marked "no-store", so browsers
don't keep it and Back asks the server again, which sends a logged-out visitor
to the log in page. Public pages for logged-out visitors are left alone,
and so are plant photos (catalog/media.py), which are the same for everyone.
"""

from django.utils.cache import add_never_cache_headers, patch_cache_control


class NoCacheWhenSignedInMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        user = getattr(request, "user", None)
        public = getattr(response, "public_file", False)
        if not public and user is not None and user.is_authenticated:
            add_never_cache_headers(response)  # no-cache, no-store, must-revalidate, max-age=0
            patch_cache_control(response, private=True)
        return response
