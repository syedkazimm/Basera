"""The one-time "where will your plants grow?" warning between the cart and checkout.

The customer picks a city; the city decides their region (the zone matching uses).
"""

from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from catalog.models import City, PlantSpecies, Region
from orders.models import CartItem, Order

FAST = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
HTMX = {"HX-Request": "true"}


@FAST
class RegionWarningTests(TestCase):
    def setUp(self):
        self.region = Region.objects.create(name="Punjab Plains")
        self.city = City.objects.create(name="Lahore", province="PUNJAB", region=self.region)
        seller = User.objects.create_user("s@example.com", "x", full_name="Sam", role=User.Role.SELLER)
        self.plant = PlantSpecies.objects.create(
            seller=seller, common_name="Neem", scientific_name="Azadirachta indica",
            light_need="Full sun", water_need="Low", suitable_soils="Loam", setting="OUTDOOR",
            price=450, stock_qty=10)
        self.customer = User.objects.create_user("c@example.com", "x", full_name="Cy Khan")
        CartItem.objects.create(user=self.customer, species=self.plant, quantity=2)
        self.client.force_login(self.customer)
        self.url = reverse("checkout_region")
        self.checkout = reverse("checkout")
        self.delivery = {"delivery_name": "Cy Khan", "delivery_address": "12 Canal Road",
                         "city": "Lahore", "phone": "0300 1234567"}

    def cart_page(self):
        return self.client.get(reverse("cart"))

    def test_the_cart_asks_first_when_no_region_is_saved(self):
        self.assertContains(self.cart_page(), f'hx-get="{self.url}"')

    def test_the_warning_opens_as_a_dialog_with_the_regions(self):
        response = self.client.get(self.url, headers=HTMX)
        for text in ("<dialog", "Where will your plants grow?", "Lahore — Punjab Plains", "Save city", "Continue without it"):
            self.assertContains(response, text)

    def test_it_only_warns_once(self):
        self.client.get(self.url, headers=HTMX)
        again = self.client.get(self.url, headers=HTMX)
        self.assertEqual(again.status_code, 204)
        self.assertEqual(again["HX-Redirect"], self.checkout)
        self.assertRedirects(self.client.get(self.url), self.checkout)
        page = self.cart_page()
        self.assertNotContains(page, self.url)
        self.assertContains(page, f'href="{self.checkout}"')

    def test_the_order_can_be_placed_after_dismissing_it(self):
        self.client.get(self.url, headers=HTMX)
        response = self.client.post(self.checkout, self.delivery)
        order = Order.objects.get()
        self.assertRedirects(response, reverse("order_summary", args=[order.pk]))
        self.customer.refresh_from_db()
        self.assertIsNone(self.customer.region)

    def test_checkout_is_never_blocked(self):
        self.assertEqual(self.client.get(self.checkout).status_code, 200)
        self.client.post(self.checkout, self.delivery)
        self.assertEqual(Order.objects.count(), 1)

    def test_it_warns_again_after_logging_in_again(self):
        self.client.get(self.url)
        self.client.logout()
        self.client.force_login(self.customer)
        self.assertContains(self.client.get(self.url), "Where will your plants grow?")

    def test_saving_a_region_goes_on_to_checkout_and_keeps_the_cart(self):
        response = self.client.post(self.url, {"city": self.city.pk}, headers=HTMX)
        self.assertEqual(response["HX-Redirect"], self.checkout)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.region, self.region)  # the zone behind Lahore
        self.assertEqual(self.customer.city, self.city)
        self.assertEqual(CartItem.objects.get().quantity, 2)
        self.assertFalse(Order.objects.exists())

    def test_a_customer_with_a_region_is_not_warned(self):
        self.customer.region = self.region
        self.customer.save()
        self.client.force_login(self.customer)
        self.assertNotContains(self.cart_page(), self.url)
        self.assertRedirects(self.client.get(self.url), self.checkout)

    def test_only_a_listed_region_can_be_saved(self):
        for value, message in (("", "Choose your city to save"), ("999", "from the list")):
            with self.subTest(value=value):
                response = self.client.post(self.url, {"city": value}, headers=HTMX)
                self.assertContains(response, message)
                self.assertNotContains(response, "<dialog")
        self.customer.refresh_from_db()
        self.assertIsNone(self.customer.region)

    def test_without_javascript_it_is_a_full_page(self):
        page = self.client.get(self.url)
        self.assertContains(page, "<html")
        self.assertContains(page, f'href="{self.checkout}"')
        response = self.client.post(self.url, {"city": self.city.pk})
        self.assertRedirects(response, self.checkout)

    def test_an_empty_cart_is_not_warned(self):
        CartItem.objects.all().delete()
        self.assertRedirects(self.client.get(self.url), self.checkout, fetch_redirect_response=False)
        self.assertNotIn("region_warned", self.client.session)

    def test_only_customers_see_it(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(User.objects.get(email="s@example.com"))
        self.assertRedirects(self.client.get(self.url), reverse("home"), fetch_redirect_response=False)

    def test_a_saved_region_cannot_be_deleted(self):
        self.customer.region = self.region
        self.customer.save()
        with self.assertRaises(ProtectedError):
            self.region.delete()
