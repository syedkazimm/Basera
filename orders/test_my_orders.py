"""Tests for My orders (US-23): the buyer's own orders, newest first, and the
detail page for each one. Another customer's order is a 404."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.tests import FAST_HASHERS

from .models import Order, OrderItem

User = get_user_model()


def make_order(user, total, **overrides):
    data = dict(
        user=user, delivery_name=user.full_name, delivery_address="12-A Canal Road",
        city="Lahore", phone="03001234567", total_amount=Decimal(total),
    )
    data.update(overrides)
    return Order.objects.create(**data)


@FAST_HASHERS
class MyOrdersTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user("ana@example.com", "x", full_name="Ana Khan")
        self.other = User.objects.create_user("bilal@example.com", "x", full_name="Bilal Ahmed")

    def test_guest_is_sent_to_log_in(self):
        response = self.client.get(reverse("my_orders"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_empty_history_says_so(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse("my_orders"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "orders/my_orders.html")
        self.assertContains(response, "You have not placed any orders yet.")

    def test_lists_only_my_orders_newest_first(self):
        older = make_order(self.customer, "900.00")
        newer = make_order(self.customer, "1500.00")
        make_order(self.other, "300.00")
        self.client.force_login(self.customer)
        response = self.client.get(reverse("my_orders"))
        orders = list(response.context["orders"])
        self.assertEqual(orders, [newer, older])
        self.assertContains(response, "Rs 1,500")
        self.assertContains(response, reverse("order_summary", args=[newer.pk]))
        self.assertNotContains(response, "Rs 300")

    def test_row_shows_the_number_of_plants(self):
        order = make_order(self.customer, "900.00")
        OrderItem.objects.create(
            order=order, species=self.make_neem(), quantity=2, unit_price=Decimal("450.00")
        )
        self.client.force_login(self.customer)
        response = self.client.get(reverse("my_orders"))
        self.assertEqual(response.context["orders"][0].plant_count, 2)

    def test_other_customers_order_detail_is_a_404(self):
        order = make_order(self.other, "300.00")
        self.client.force_login(self.customer)
        response = self.client.get(reverse("order_summary", args=[order.pk]))
        self.assertEqual(response.status_code, 404)

    def test_sellers_are_refused(self):
        seller = User.objects.create_user("sam@basera.test", "x", full_name="Sam", role=User.Role.SELLER)
        self.client.force_login(seller)
        response = self.client.get(reverse("my_orders"), follow=True)
        self.assertRedirects(response, reverse("home"))

    def make_neem(self):
        from catalog.models import PlantSpecies

        seller = User.objects.create_user("seller@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        return PlantSpecies.objects.create(
            seller=seller, common_name="Neem", scientific_name="Azadirachta indica",
            description="A test plant.", light_need="Full sun", water_need="Low",
            suitable_soils="Loam", setting=PlantSpecies.Setting.OUTDOOR,
            ecological_role="Feeds bees.", price=Decimal("450.00"), stock_qty=10,
        )
