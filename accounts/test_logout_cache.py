"""Back after logging out must not show a signed-in page.

The server always logged people out properly; the problem was the browser
showing its cached copy of the last page. Signed-in pages are now sent with
Cache-Control: no-store (accounts.middleware), and signed-in pages reload
themselves if a browser restores them from its back/forward cache.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

User = get_user_model()


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class LogoutBackButtonTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user(
            "seller@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.customer = User.objects.create_user("ana@example.com", "x", full_name="Ana Khan")

    def assertNotStored(self, response):
        cache = response.headers.get("Cache-Control", "")
        for part in ("no-store", "no-cache", "must-revalidate", "private", "max-age=0"):
            self.assertIn(part, cache)

    def test_signed_in_pages_are_never_cached(self):
        pages = {
            self.seller: ["home", "seller_listings", "listing_add", "profile", "catalogue"],
            self.customer: ["home", "cart", "grow_profiles", "profile", "catalogue"],
        }
        for user, names in pages.items():
            self.client.force_login(user)
            for name in names:
                with self.subTest(user=user.email, page=name):
                    response = self.client.get(reverse(name))
                    self.assertEqual(response.status_code, 200)
                    self.assertNotStored(response)
            self.client.logout()

    def test_public_pages_for_visitors_can_still_be_cached(self):
        for name in ("login", "catalogue"):
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertNotIn("no-store", response.headers.get("Cache-Control", ""))

    def test_after_logging_out_the_page_sends_you_to_log_in(self):
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(reverse("seller_listings")).status_code, 200)
        self.client.post(reverse("logout"))
        # What the browser gets when Back asks the server again.
        response = self.client.get(reverse("seller_listings"))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('seller_listings')}")

    def test_signed_in_pages_reload_if_restored_from_memory(self):
        self.client.force_login(self.customer)
        self.assertContains(self.client.get(reverse("catalogue")), " data-signed-in>")
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("catalogue")), "data-signed-in")
