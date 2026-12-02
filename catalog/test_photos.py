"""Plant pictures: every card shows the photo, or the leaf placeholder."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.models import PlantSpecies
from orders.models import Order, OrderItem


class PlantPhotoTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.seller = users.create_user(email="s@x.test", password="Zq9!longpass",
                                        full_name="Seller", role="SELLER")
        self.buyer = users.create_user(email="c@x.test", password="Zq9!longpass",
                                       full_name="Buyer", role="CUSTOMER")
        self.plant = PlantSpecies.objects.create(
            seller=self.seller, common_name="Neem", scientific_name="Azadirachta indica",
            price=100, stock_qty=5, setting="BOTH")

    def test_a_missing_file_falls_back_to_the_placeholder(self):
        """A saved photo whose file is gone must not show as a broken picture."""
        self.plant.image = "species/gone.jpg"
        self.assertFalse(self.plant.has_photo)
        self.assertIn("placeholder", self.plant.photo_url)

    def test_order_pages_show_a_picture_for_each_plant(self):
        order = Order.objects.create(
            user=self.buyer, total_amount=100, delivery_name="Buyer",
            delivery_address="House 1", city="Lahore", phone="03001234567")
        OrderItem.objects.create(order=order, species=self.plant, species_name="Neem",
                                 unit_price=100, quantity=1)
        pages = [(self.buyer, reverse("order_summary", args=[order.pk])),
                 (self.buyer, reverse("cancel_order", args=[order.pk])),
                 (self.seller, reverse("seller_orders"))]
        for user, url in pages:
            with self.subTest(url=url):
                self.client.force_login(user)
                self.assertContains(self.client.get(url), self.plant.photo_url)
