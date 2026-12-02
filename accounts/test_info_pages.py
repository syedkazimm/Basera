from django.test import TestCase
from django.urls import reverse

from .models import User


class InfoPageTests(TestCase):
    pages = ("about", "help", "privacy", "terms")

    def test_pages_have_content_and_need_no_login(self):
        for name in self.pages:
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertTemplateUsed(response, f"accounts/{name}.html")
                self.assertNotContains(response, "coming soon")
                self.assertNotContains(response, "placeholder page")

    def test_pages_open_for_every_role(self):
        for role in User.Role.values:
            user = User.objects.create_user(f"{role.lower()}@basera.test", "x", full_name="Ana Khan", role=role)
            self.client.force_login(user)
            for name in self.pages:
                with self.subTest(role=role, name=name):
                    self.assertEqual(self.client.get(reverse(name)).status_code, 200)
