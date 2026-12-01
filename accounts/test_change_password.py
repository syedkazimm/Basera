"""US-04: change the password from My profile.

The current password is required, the project's password rules apply to the new
one, the password really changes, and the user stays logged in afterwards.
"""

from django.contrib.auth import authenticate, get_user_model
from django.test import TestCase
from django.urls import reverse

from .tests import FAST_HASHERS

User = get_user_model()


@FAST_HASHERS
class ChangePasswordTests(TestCase):
    url = reverse("change_password")

    def setUp(self):
        self.user = User.objects.create_user(
            "ana@example.com", "Old-Pass-2026", full_name="Ana Khan",
            phone="03001234567",
        )

    def post(self, old, new1, new2=None):
        return self.client.post(
            self.url,
            {"old_password": old, "new_password1": new1, "new_password2": new2 or new1},
        )

    def test_logged_out_user_is_sent_to_log_in(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}")

    def test_page_opens_for_the_signed_in_user(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/change_password.html")
        self.assertContains(response, 'name="old_password"')
        self.assertContains(response, 'name="new_password1"')
        self.assertContains(response, 'name="new_password2"')

    def test_the_profile_link_opens_the_real_page(self):
        """It used to be a "coming soon" page behind the same link."""
        self.client.force_login(self.user)
        response = self.client.get(reverse("profile"))
        self.assertContains(response, f'href="{self.url}"')

    def test_wrong_current_password_is_refused(self):
        self.client.force_login(self.user)
        response = self.post("not-my-password", "Brand-New-2026")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Your old password was entered incorrectly")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Old-Pass-2026"))

    def test_mismatched_confirmation_is_refused(self):
        self.client.force_login(self.user)
        response = self.post("Old-Pass-2026", "Brand-New-2026", "Brand-New-2027")
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Old-Pass-2026"))

    def test_a_new_password_must_pass_the_project_rules(self):
        self.client.force_login(self.user)
        response = self.post("Old-Pass-2026", "12345678")
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Old-Pass-2026"))

    def test_a_good_password_is_saved_and_the_user_stays_logged_in(self):
        self.client.force_login(self.user)
        response = self.post("Old-Pass-2026", "Brand-New-2026")
        self.assertRedirects(response, reverse("profile"))

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Brand-New-2026"))
        self.assertEqual(authenticate(username="ana@example.com", password="Brand-New-2026"), self.user)

        # Still signed in: a protected page opens instead of redirecting to login.
        self.assertEqual(self.client.get(reverse("profile")).status_code, 200)

    def test_the_change_is_confirmed_on_the_profile_page(self):
        self.client.force_login(self.user)
        self.post("Old-Pass-2026", "Brand-New-2026")
        response = self.client.get(reverse("profile"))
        self.assertContains(response, "Your password has been changed.")
