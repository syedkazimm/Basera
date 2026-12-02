"""The seller's Earnings and Packing guide pages."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.tests import FAST_HASHERS

from .models import Order, OrderItem
from .test_checkout import make_species

User = get_user_model()


@FAST_HASHERS
class SellerEarningsTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user("seller@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.rival = User.objects.create_user("rival@basera.test", "x", full_name="Rita Rival", role=User.Role.SELLER)
        self.customer = User.objects.create_user("ana@example.com", "x", full_name="Ana Khan")
        self.neem = make_species(self.seller, "Neem")
        self.tulsi = make_species(self.rival, "Tulsi", price=Decimal("200.00"))

    def order(self, status, species, quantity, price):
        order = Order.objects.create(
            user=self.customer, status=status, delivery_name="Ana Khan", delivery_address="12-A Canal Road",
            city="Lahore", phone="03001234567", total_amount=price * quantity,
        )
        OrderItem.objects.create(order=order, species=species, quantity=quantity, unit_price=price)

    def test_totals_cover_only_this_sellers_uncancelled_lines(self):
        self.order(Order.Status.DELIVERED, self.neem, 2, Decimal("450"))
        self.order(Order.Status.PENDING, self.neem, 1, Decimal("450"))
        self.order(Order.Status.CANCELLED, self.neem, 5, Decimal("450"))
        self.order(Order.Status.DELIVERED, self.tulsi, 3, Decimal("200"))
        self.client.force_login(self.seller)
        response = self.client.get(reverse("seller_earnings"))
        self.assertEqual(response.context["totals"],
                         {"all_time": 1350, "delivered": 900, "on_the_way": 450, "units": 3})
        self.assertContains(response, "Neem")
        self.assertNotContains(response, "Tulsi")

    def test_no_sales_shows_an_empty_message(self):
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse("seller_earnings")), "No sales yet")

    def test_only_sellers_can_open_the_pages(self):
        for name in ("seller_earnings", "seller_guide"):
            with self.subTest(name=name):
                self.client.logout()
                self.assertEqual(self.client.get(reverse(name)).status_code, 302)
                self.client.force_login(self.customer)
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)
                self.client.force_login(self.seller)
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
