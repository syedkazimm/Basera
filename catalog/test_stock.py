"""US-15 Manage stock and availability.

Acceptance criteria:
- At stock 0 the plant shows "Out of stock" and can't be added to a cart.
- Stock goes down by itself when an order is placed.
Plus the seller's - / + buttons and the For sale switch on My plants.
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from orders.models import CartItem, Order

from .models import PlantSpecies
from .queries import visible_species

User = get_user_model()
FAST = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])


def make_species(seller, name, **overrides):
    data = dict(
        seller=seller, common_name=name, scientific_name=f"{name} indica", description="A test plant.",
        light_need="Full sun", water_need="Low", suitable_soils="Loam", setting="OUTDOOR",
        ecological_role="Food", price=Decimal("450"), stock_qty=10,
    )
    data.update(overrides)
    return PlantSpecies.objects.create(**data)


@FAST
class StockButtonsTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user("seller@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.other = User.objects.create_user("other@basera.test", "x", full_name="Other Seller", role=User.Role.SELLER)
        self.buyer = User.objects.create_user("buyer@basera.test", "x", full_name="Bea Buyer")
        self.neem = make_species(self.seller, "Neem", stock_qty=10)
        self.url = reverse("listing_stock", args=[self.neem.pk])

    def stock(self):
        self.neem.refresh_from_db()
        return self.neem.stock_qty

    def test_plus_and_minus_change_the_stock_by_one(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, {"step": "up"})
        self.assertRedirects(response, reverse("seller_listings"))
        self.assertEqual(self.stock(), 11)
        self.client.post(self.url, {"step": "down"})
        self.client.post(self.url, {"step": "down"})
        self.assertEqual(self.stock(), 9)

    def test_stock_never_goes_below_zero(self):
        self.neem.stock_qty = 0
        self.neem.save()
        self.client.force_login(self.seller)
        self.client.post(self.url, {"step": "down"})
        self.assertEqual(self.stock(), 0)
        response = self.client.get(reverse("seller_listings"))
        self.assertContains(response, 'value="down" disabled')

    def test_search_and_filter_are_kept_after_a_change(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, {"step": "up", "q": "ne", "status": "active"})
        self.assertRedirects(response, reverse("seller_listings") + "?q=ne&status=active")

    def test_with_htmx_only_the_table_comes_back(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, {"step": "up"}, HTTP_HX_REQUEST="true")
        self.assertTemplateUsed(response, "catalog/_my_listings_results.html")
        self.assertContains(response, 'aria-label="Stock of Neem">11<')

    def test_only_the_owner_can_change_stock(self):
        for user in (self.other, self.buyer):
            self.client.force_login(user)
            self.assertEqual(self.client.post(self.url, {"step": "up"}).status_code, 403)
        self.assertEqual(self.stock(), 10)

    def test_stock_change_needs_a_post(self):
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(self.url, {"step": "up"}).status_code, 405)
        self.assertEqual(self.stock(), 10)


@FAST
class ForSaleSwitchTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user("seller@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.other = User.objects.create_user("other@basera.test", "x", full_name="Other Seller", role=User.Role.SELLER)
        self.buyer = User.objects.create_user("buyer@basera.test", "x", full_name="Bea Buyer")
        self.neem = make_species(self.seller, "Neem")
        self.url = reverse("listing_for_sale", args=[self.neem.pk])

    def test_off_hides_the_plant_from_buyers_and_carts(self):
        CartItem.objects.create(user=self.buyer, species=self.neem, quantity=1)
        self.client.force_login(self.seller)
        self.client.post(self.url, {"for_sale": "off"})
        self.neem.refresh_from_db()
        self.assertFalse(self.neem.is_active)
        self.assertFalse(self.neem.is_removed)  # paused, not removed
        self.assertNotIn(self.neem, visible_species())
        self.assertFalse(CartItem.objects.filter(species=self.neem).exists())
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse("species_detail", args=[self.neem.pk])).status_code, 404)

    def test_on_brings_it_back(self):
        self.neem.is_active = False
        self.neem.save()
        self.client.force_login(self.seller)
        self.client.post(self.url, {"for_sale": "on"})
        self.neem.refresh_from_db()
        self.assertTrue(self.neem.is_active)
        self.assertIn(self.neem, visible_species())

    def test_switch_shows_its_state(self):
        self.client.force_login(self.seller)
        response = self.client.get(reverse("seller_listings"))
        self.assertContains(response, 'role="switch" aria-checked="true"')
        self.client.post(self.url, {"for_sale": "off"})
        response = self.client.get(reverse("seller_listings"))
        self.assertContains(response, 'role="switch" aria-checked="false"')
        self.assertContains(response, ">Inactive<")

    def test_only_the_owner_can_switch(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.url, {"for_sale": "off"}).status_code, 403)
        self.neem.refresh_from_db()
        self.assertTrue(self.neem.is_active)


@FAST
class OutOfStockTests(TestCase):
    """At stock 0: shown as Out of stock, and add-to-cart is blocked on the server too."""

    def setUp(self):
        self.seller = User.objects.create_user("seller@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.buyer = User.objects.create_user("buyer@basera.test", "x", full_name="Bea Buyer")
        self.amaltas = make_species(self.seller, "Amaltas", stock_qty=0)

    def test_stays_listed_but_shows_out_of_stock(self):
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(reverse("catalogue")), "Out of stock")
        response = self.client.get(reverse("species_detail", args=[self.amaltas.pk]))
        self.assertContains(response, "Out of stock")
        self.assertNotContains(response, reverse("cart_add", args=[self.amaltas.pk]))

    def test_cannot_be_added_to_a_cart_even_by_a_direct_post(self):
        self.client.force_login(self.buyer)
        self.client.post(reverse("cart_add", args=[self.amaltas.pk]), {"quantity": 1})
        self.assertFalse(CartItem.objects.filter(species=self.amaltas).exists())

    def test_seller_sees_out_of_stock_on_my_plants(self):
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse("seller_listings")), ">Out of stock<")


@FAST
class OrderLowersStockTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user("seller@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.buyer = User.objects.create_user("buyer@basera.test", "x", full_name="Bea Buyer", phone="+92 300 1234567")
        self.neem = make_species(self.seller, "Neem", stock_qty=10)
        CartItem.objects.create(user=self.buyer, species=self.neem, quantity=3)
        self.client.force_login(self.buyer)
        self.data = {"delivery_name": "Bea Buyer", "delivery_address": "12-A Canal Road",
                     "city": "Lahore", "phone": "0300 1234567"}

    def test_placing_an_order_lowers_stock(self):
        self.client.post(reverse("checkout"), self.data)
        self.assertEqual(Order.objects.count(), 1)
        self.neem.refresh_from_db()
        self.assertEqual(self.neem.stock_qty, 7)

    def test_buying_the_last_ones_makes_it_out_of_stock(self):
        CartItem.objects.filter(user=self.buyer).update(quantity=10)
        self.client.post(reverse("checkout"), self.data)
        self.neem.refresh_from_db()
        self.assertEqual(self.neem.stock_qty, 0)
        self.assertContains(self.client.get(reverse("species_detail", args=[self.neem.pk])), "Out of stock")

    def test_cannot_order_more_than_is_left(self):
        PlantSpecies.objects.filter(pk=self.neem.pk).update(stock_qty=2)  # someone else bought some
        self.client.post(reverse("checkout"), self.data)
        self.assertFalse(Order.objects.exists())
        self.neem.refresh_from_db()
        self.assertEqual(self.neem.stock_qty, 2)
