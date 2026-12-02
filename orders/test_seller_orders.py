"""US-25: seller order fulfilment."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.tests import FAST_HASHERS

from .models import Order, OrderItem
from .test_checkout import make_species

User = get_user_model()


@FAST_HASHERS
class SellerOrdersTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user("seller@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.rival = User.objects.create_user("rival@basera.test", "x", full_name="Rita Rival", role=User.Role.SELLER)
        self.customer = User.objects.create_user("ana@example.com", "x", full_name="Ana Khan")
        self.neem = make_species(self.seller, "Neem")
        self.tulsi = make_species(self.rival, "Tulsi", price=Decimal("200.00"))
        self.order = Order.objects.create(
            user=self.customer, delivery_name="Ana Khan", delivery_address="12-A Canal Road",
            city="Lahore", phone="03001234567", total_amount=Decimal("1100.00"),
        )
        OrderItem.objects.create(order=self.order, species=self.neem, quantity=2, unit_price=Decimal("450.00"))
        OrderItem.objects.create(order=self.order, species=self.tulsi, quantity=1, unit_price=Decimal("200.00"))
        self.other_order = Order.objects.create(
            user=self.customer, delivery_name="Ana Khan", delivery_address="9 Mall Road",
            city="Karachi", phone="03001234567", total_amount=Decimal("200.00"),
        )
        OrderItem.objects.create(order=self.other_order, species=self.tulsi, quantity=1, unit_price=Decimal("200.00"))
        self.url = reverse("seller_orders")
        self.advance = reverse("advance_order", args=[self.order.pk])
        self.client.force_login(self.seller)

    def status_of(self, order):
        order.refresh_from_db()
        return order.status

    def test_guest_is_sent_to_log_in(self):
        self.client.logout()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_customers_get_403(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.advance).status_code, 403)

    def test_seller_sees_only_orders_with_their_plants(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "orders/seller_orders.html")
        self.assertEqual([o.pk for o in response.context["orders"]], [self.order.pk])
        self.assertContains(response, self.order.number)
        self.assertNotContains(response, self.other_order.number)

    def test_card_lists_only_the_sellers_own_plants_and_subtotal(self):
        response = self.client.get(self.url)
        self.assertContains(response, "Neem")
        self.assertNotContains(response, "Tulsi")
        self.assertContains(response, "Your plants: Rs 900")
        self.assertContains(response, "12-A Canal Road")

    def test_filter_by_status(self):
        Order.objects.filter(pk=self.order.pk).update(status=Order.Status.SHIPPED)
        self.assertEqual(len(self.client.get(self.url, {"status": "SHIPPED"}).context["orders"]), 1)
        self.assertEqual(len(self.client.get(self.url, {"status": "PENDING"}).context["orders"]), 0)
        self.assertEqual(len(self.client.get(self.url, {"status": "nonsense"}).context["orders"]), 1)

    def test_empty_state(self):
        self.client.force_login(User.objects.create_user("new@basera.test", "x", full_name="New", role=User.Role.SELLER))
        self.assertContains(self.client.get(self.url), "No orders here yet")

    def test_status_moves_one_step_at_a_time(self):
        expected = [Order.Status.CONFIRMED, Order.Status.SHIPPED, Order.Status.DELIVERED]
        for status in expected:
            self.client.post(self.advance)
            self.assertEqual(self.status_of(self.order), status)

    def test_delivered_cannot_move_further(self):
        Order.objects.filter(pk=self.order.pk).update(status=Order.Status.DELIVERED)
        response = self.client.post(self.advance, follow=True)
        self.assertContains(response, "cannot move any further")
        self.assertEqual(self.status_of(self.order), Order.Status.DELIVERED)

    def test_cancelled_cannot_move(self):
        Order.objects.filter(pk=self.order.pk).update(status=Order.Status.CANCELLED)
        response = self.client.post(self.advance, follow=True)
        self.assertContains(response, "cannot move any further")
        self.assertEqual(self.status_of(self.order), Order.Status.CANCELLED)
        self.assertNotContains(self.client.get(self.url), self.advance)

    def test_stale_button_does_not_skip_a_step(self):
        self.client.post(self.advance, {"from_status": "PENDING"})
        response = self.client.post(self.advance, {"from_status": "PENDING"}, follow=True)
        self.assertContains(response, "already confirmed")
        self.assertEqual(self.status_of(self.order), Order.Status.CONFIRMED)

    def test_order_without_my_plants_is_a_404(self):
        response = self.client.post(reverse("advance_order", args=[self.other_order.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.status_of(self.other_order), Order.Status.PENDING)

    def test_advance_is_post_only(self):
        self.assertEqual(self.client.get(self.advance).status_code, 405)

    def test_filter_is_kept_after_moving(self):
        response = self.client.post(self.advance, {"status": "PENDING"})
        self.assertRedirects(response, f"{self.url}?status=PENDING", fetch_redirect_response=False)

    def test_customer_sees_the_new_status_and_loses_the_cancel_button(self):
        self.client.post(self.advance)
        self.client.force_login(self.customer)
        response = self.client.get(reverse("order_summary", args=[self.order.pk]))
        self.assertContains(response, "Confirmed")
        self.assertNotContains(response, reverse("cancel_order", args=[self.order.pk]))
        self.assertContains(self.client.get(reverse("my_orders")), "Confirmed")
