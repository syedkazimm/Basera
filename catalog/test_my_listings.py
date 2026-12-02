"""US-16 My listings dashboard (My plants)."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import PlantSpecies

User = get_user_model()


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class MyListingsTests(TestCase):
    url = reverse("seller_listings")

    def setUp(self):
        self.seller = User.objects.create_user(
            "seller@basera.test", "x", full_name="Green Roots Nursery", role=User.Role.SELLER)
        self.other_seller = User.objects.create_user(
            "other@basera.test", "x", full_name="Other Nursery", role=User.Role.SELLER)
        self.buyer = User.objects.create_user(
            "buyer@basera.test", "x", full_name="Bea Buyer", role=User.Role.CUSTOMER)

    def make(self, name, seller=None, scientific=None, **extra):
        values = {"price": Decimal("450"), "stock_qty": 5, **extra}
        return PlantSpecies.objects.create(
            seller=seller or self.seller, common_name=name, scientific_name=scientific or f"{name} indica",
            description="x", light_need="Full sun", water_need="Low", suitable_soils="Loam",
            setting="OUTDOOR", ecological_role="Food", **values)

    def names(self, response):
        return [p.common_name for p in response.context["listings"]]

    # ---------- Who can open it ----------

    def test_logged_out_user_is_sent_to_login(self):
        self.assertRedirects(self.client.get(self.url), f"{reverse('login')}?next={self.url}")

    def test_customers_get_403(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_header_and_home_links_open_the_real_page(self):
        self.client.force_login(self.seller)
        response = self.client.get(self.url)
        self.assertTemplateUsed(response, "catalog/my_listings.html")
        self.assertNotContains(response, "Coming soon")
        self.assertContains(response, f'href="{self.url}" class="is-active" aria-current="page">My plants')

    # ---------- Only my plants, with price, stock and status ----------

    def test_shows_only_my_plants_that_are_not_removed(self):
        self.make("Neem")
        removed = self.make("Jand")
        removed.remove()
        self.make("Shisham", seller=self.other_seller)

        self.client.force_login(self.seller)
        response = self.client.get(self.url)
        self.assertEqual(self.names(response), ["Neem"])
        self.assertNotContains(response, "Shisham")
        self.assertNotContains(response, "Jand")

    def test_each_row_has_price_stock_status_and_actions(self):
        neem = self.make("Neem", price=Decimal("450"), stock_qty=24)
        self.make("Amaltas", stock_qty=0)
        self.make("Kachnar", is_active=False)

        self.client.force_login(self.seller)
        response = self.client.get(self.url)
        self.assertEqual(self.names(response), ["Amaltas", "Kachnar", "Neem"])
        self.assertContains(response, "Rs 450")
        self.assertContains(response, 'aria-label="Stock of Neem">24<')
        self.assertContains(response, ">Active<")
        self.assertContains(response, ">Out of stock<")
        self.assertContains(response, ">Inactive<")
        self.assertContains(response, reverse("listing_edit", args=[neem.pk]))
        self.assertContains(response, reverse("listing_remove", args=[neem.pk]))
        self.assertContains(response, "Showing 3 of 3")

    # ---------- Search and filter ----------

    def test_search_by_name_ignores_letter_case(self):
        self.make("Neem")
        self.make("Shisham", scientific="Dalbergia sissoo")
        self.client.force_login(self.seller)
        for term in ("neem", "NEEM", "Ne"):
            with self.subTest(term=term):
                self.assertEqual(self.names(self.client.get(self.url, {"q": term})), ["Neem"])
        self.assertEqual(self.names(self.client.get(self.url, {"q": "dalbergia"})), ["Shisham"])

    def test_search_never_shows_another_sellers_plants(self):
        self.make("Shisham", seller=self.other_seller)
        self.client.force_login(self.seller)
        self.assertEqual(self.names(self.client.get(self.url, {"q": "Shisham"})), [])

    def test_filter_active_and_inactive_with_counts(self):
        self.make("Neem")
        self.make("Amaltas", stock_qty=0)  # out of stock is still active
        self.make("Kachnar", is_active=False)
        self.client.force_login(self.seller)

        response = self.client.get(self.url, {"status": "active"})
        self.assertEqual(self.names(response), ["Amaltas", "Neem"])
        self.assertEqual({f["key"]: f["count"] for f in response.context["filters"]},
                         {"all": 3, "active": 2, "inactive": 1})
        self.assertContains(response, "All · 3")
        self.assertContains(response, "Inactive · 1")

        self.assertEqual(self.names(self.client.get(self.url, {"status": "inactive"})), ["Kachnar"])
        self.assertEqual(len(self.names(self.client.get(self.url, {"status": "nonsense"}))), 3)

    def test_search_and_filter_together(self):
        self.make("Neem")
        self.make("Neem Dwarf", is_active=False)
        self.client.force_login(self.seller)
        response = self.client.get(self.url, {"q": "neem", "status": "inactive"})
        self.assertEqual(self.names(response), ["Neem Dwarf"])
        # Filter links keep the search term.
        self.assertContains(response, "?status=active&amp;q=neem")

    def test_typing_in_the_search_box_returns_just_the_results(self):
        self.make("Neem")
        self.client.force_login(self.seller)
        response = self.client.get(self.url, {"q": "neem"}, HTTP_HX_REQUEST="true")
        self.assertTemplateUsed(response, "catalog/_my_listings_results.html")
        self.assertTemplateNotUsed(response, "catalog/my_listings.html")
        self.assertContains(response, 'hx-swap-oob="true"')  # filter counts update too

    # ---------- Empty states ----------

    def test_empty_state_when_no_plants_yet(self):
        self.client.force_login(self.seller)
        response = self.client.get(self.url)
        self.assertContains(response, "No plants yet")
        self.assertContains(response, reverse("listing_add"))

    def test_empty_state_when_nothing_matches(self):
        self.make("Neem")
        self.client.force_login(self.seller)
        response = self.client.get(self.url, {"q": "baobab"})
        self.assertContains(response, "No plants match")
        self.assertContains(response, "Nothing matches “baobab”.")
        response = self.client.get(self.url, {"status": "inactive"})
        self.assertContains(response, "You have no inactive plants.")
