"""US-22 and US-24: order number, confirmation email, grow profile on the order, and cancelling a pending order."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from accounts.tests import FAST_HASHERS
from catalog.models import Region
from growprofiles.models import GrowProfile

from .models import CartItem, Order, OrderItem
from .test_checkout import GOOD_PHONE, make_species

User = get_user_model()


def make_profile(user, name="Balcony"):
    region, _ = Region.objects.get_or_create(name="Test region")
    return GrowProfile.objects.create(
        user=user, region=region, name=name, space_type="Balcony", sunlight="Full sun",
        soil_type="Loam", water_availability="Low", purpose="Shade",
    )


@FAST_HASHERS
class PlaceOrderExtrasTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user("seller@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.customer = User.objects.create_user("ana@example.com", "x", full_name="Ana Khan")
        self.neem = make_species(self.seller, "Neem")
        self.data = {
            "delivery_name": "Ana Khan", "delivery_address": "12-A Canal Road",
            "city": "Lahore", "phone": GOOD_PHONE,
        }
        self.client.force_login(self.customer)

    def checkout(self):
        CartItem.objects.update_or_create(user=self.customer, species=self.neem, defaults={"quantity": 2})
        return self.client.post(reverse("checkout"), self.data)

    def test_order_number_is_zero_padded(self):
        self.checkout()
        order = Order.objects.get()
        self.assertEqual(order.number, f"BSR-{order.pk:06d}")
        self.assertRegex(order.number, r"^BSR-\d{6}$")

    def test_summary_page_shows_the_order_number(self):
        self.checkout()
        order = Order.objects.get()
        response = self.client.get(reverse("order_summary", args=[order.pk]))
        self.assertContains(response, order.number)

    def test_confirmation_email_is_sent_to_the_buyer(self):
        self.checkout()
        order = Order.objects.get()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["ana@example.com"])
        self.assertIn(order.number, message.subject)
        self.assertIn("Neem x 2", message.body)
        self.assertIn("Rs 900", message.body)
        self.assertIn("Cash on Delivery", message.body)

    def test_no_email_when_the_order_is_blocked(self):
        CartItem.objects.create(user=self.customer, species=self.neem, quantity=2)
        self.client.post(reverse("checkout"), {**self.data, "phone": "042 3577 0000"})
        self.assertEqual(len(mail.outbox), 0)

    def test_order_without_matches_has_no_grow_profile(self):
        self.checkout()
        self.assertIsNone(Order.objects.get().grow_profile)

    def test_adding_from_matches_attaches_the_grow_profile(self):
        profile = make_profile(self.customer)
        self.client.post(reverse("cart_add", args=[self.neem.pk]), {"quantity": 2, "grow_profile": profile.pk})
        self.client.post(reverse("checkout"), self.data)
        self.assertEqual(Order.objects.get().grow_profile, profile)

    def test_the_profile_is_used_once(self):
        profile = make_profile(self.customer)
        self.client.post(reverse("cart_add", args=[self.neem.pk]), {"grow_profile": profile.pk})
        self.client.post(reverse("checkout"), self.data)
        self.client.post(reverse("cart_add", args=[self.neem.pk]), {})
        self.client.post(reverse("checkout"), self.data)
        self.assertEqual(Order.objects.count(), 2)
        self.assertIsNone(Order.objects.order_by("-pk").first().grow_profile)

    def test_someone_elses_grow_profile_is_ignored(self):
        other = User.objects.create_user("bilal@example.com", "x", full_name="Bilal Ahmed")
        profile = make_profile(other, name="Roof")
        self.client.post(reverse("cart_add", args=[self.neem.pk]), {"grow_profile": profile.pk})
        self.client.post(reverse("checkout"), self.data)
        self.assertIsNone(Order.objects.get().grow_profile)

    def test_a_junk_grow_profile_value_is_ignored(self):
        self.client.post(reverse("cart_add", args=[self.neem.pk]), {"grow_profile": "abc"})
        self.client.post(reverse("checkout"), self.data)
        self.assertIsNone(Order.objects.get().grow_profile)


@FAST_HASHERS
class CancelOrderTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user("seller@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.customer = User.objects.create_user("ana@example.com", "x", full_name="Ana Khan")
        self.other = User.objects.create_user("bilal@example.com", "x", full_name="Bilal Ahmed")
        self.neem = make_species(self.seller, "Neem", stock_qty=8)
        self.tulsi = make_species(self.seller, "Tulsi", price=Decimal("200.00"), stock_qty=3)
        self.order = Order.objects.create(
            user=self.customer, delivery_name="Ana Khan", delivery_address="12-A Canal Road",
            city="Lahore", phone="03001234567", total_amount=Decimal("1100.00"),
        )
        OrderItem.objects.create(order=self.order, species=self.neem, quantity=2, unit_price=Decimal("450.00"))
        OrderItem.objects.create(order=self.order, species=self.tulsi, quantity=1, unit_price=Decimal("200.00"))
        self.url = reverse("cancel_order", args=[self.order.pk])
        self.client.force_login(self.customer)

    def test_pending_order_shows_a_cancel_button(self):
        response = self.client.get(reverse("order_summary", args=[self.order.pk]))
        self.assertContains(response, self.url)

    def test_other_statuses_hide_the_cancel_button(self):
        for status in (Order.Status.CONFIRMED, Order.Status.SHIPPED, Order.Status.DELIVERED, Order.Status.CANCELLED):
            with self.subTest(status=status):
                Order.objects.filter(pk=self.order.pk).update(status=status)
                response = self.client.get(reverse("order_summary", args=[self.order.pk]))
                self.assertNotContains(response, self.url)

    def test_confirm_page_does_not_cancel(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "orders/cancel_order.html")
        self.assertContains(response, self.order.number)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)

    def test_post_cancels_and_returns_stock(self):
        response = self.client.post(self.url, follow=True)
        self.assertRedirects(response, reverse("order_summary", args=[self.order.pk]))
        self.order.refresh_from_db()
        self.neem.refresh_from_db()
        self.tulsi.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CANCELLED)
        self.assertEqual(self.neem.stock_qty, 10)
        self.assertEqual(self.tulsi.stock_qty, 4)
        self.assertContains(response, "was cancelled")

    def test_second_cancel_does_not_return_stock_twice(self):
        self.client.post(self.url)
        self.client.post(self.url)
        self.neem.refresh_from_db()
        self.assertEqual(self.neem.stock_qty, 10)

    def test_non_pending_order_cannot_be_cancelled(self):
        for status in (Order.Status.CONFIRMED, Order.Status.SHIPPED, Order.Status.DELIVERED):
            with self.subTest(status=status):
                Order.objects.filter(pk=self.order.pk).update(status=status)
                response = self.client.post(self.url, follow=True)
                self.assertContains(response, "can no longer be cancelled")
                self.order.refresh_from_db()
                self.neem.refresh_from_db()
                self.assertEqual(self.order.status, status)
                self.assertEqual(self.neem.stock_qty, 8)

    def test_confirm_page_for_a_non_pending_order_redirects_away(self):
        Order.objects.filter(pk=self.order.pk).update(status=Order.Status.SHIPPED)
        response = self.client.get(self.url)
        self.assertRedirects(response, reverse("order_summary", args=[self.order.pk]))

    def test_someone_elses_order_is_a_404(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url).status_code, 404)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)

    def test_guest_is_sent_to_log_in(self):
        self.client.logout()
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_sellers_are_refused(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, follow=True)
        self.assertRedirects(response, reverse("home"))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)

    def test_cancelled_order_stays_in_my_orders(self):
        self.client.post(self.url)
        response = self.client.get(reverse("my_orders"))
        self.assertContains(response, self.order.number)
        self.assertContains(response, "Cancelled")
