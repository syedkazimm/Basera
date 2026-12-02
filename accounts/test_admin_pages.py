"""The admin workspace pages: Users, Reports and Settings."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from orders.models import Order, OrderItem
from orders.test_checkout import make_species

from .models import User
from .tests import FAST_HASHERS

PAGES = ("admin_users", "admin_reports", "admin_settings")


@FAST_HASHERS
class AdminPagesTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("boss@basera.test", "x", full_name="Bo Boss", role=User.Role.ADMIN)
        self.seller = User.objects.create_user("sam@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.customer = User.objects.create_user("ana@example.com", "x", full_name="Ana Khan")

    def test_only_admins_can_open_them(self):
        for name in PAGES:
            with self.subTest(name=name):
                self.client.logout()
                self.assertEqual(self.client.get(reverse(name)).status_code, 302)
                for user in (self.customer, self.seller):
                    self.client.force_login(user)
                    self.assertEqual(self.client.get(reverse(name)).status_code, 403)
                self.client.force_login(self.admin)
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_users_can_be_searched_and_filtered_by_role(self):
        self.client.force_login(self.admin)
        url = reverse("admin_users")
        found = lambda query: [u.email for u in self.client.get(url, query).context["page"]]
        self.assertEqual(found({"q": "khan"}), ["ana@example.com"])
        self.assertEqual(found({"role": "SELLER"}), ["sam@basera.test"])
        self.assertEqual(len(found({"role": "nonsense"})), 3)
        self.assertContains(self.client.get(url, {"q": "zzz"}), "No users match")

    def test_reports_leave_cancelled_orders_out_of_sales(self):
        neem = make_species(self.seller, "Neem")
        for status in (Order.Status.DELIVERED, Order.Status.CANCELLED):
            order = Order.objects.create(
                user=self.customer, status=status, delivery_name="Ana Khan", delivery_address="12-A Canal Road",
                city="Lahore", phone="03001234567", total_amount=Decimal("900"),
            )
            OrderItem.objects.create(order=order, species=neem, quantity=2, unit_price=Decimal("450"))
        self.client.force_login(self.admin)
        response = self.client.get(reverse("admin_reports"))
        self.assertEqual(dict(response.context["statuses"])["Cancelled"], 1)
        self.assertEqual([m["total"] for m in response.context["months"]], [900])
        self.assertEqual([s["units"] for s in response.context["sellers"]], [2])
