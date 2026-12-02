"""Seller listing pages.

US-13 Create a species listing (Add a plant).
US-14 Edit or remove a listing.
"""

import io
import os
import shutil
import tempfile
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from orders.models import CartItem, Order, OrderItem

from .models import PlantSpecies, Region, StoredFile
from .queries import visible_species

User = get_user_model()
TEMP_MEDIA = tempfile.mkdtemp(prefix="basera-test-media-")
REGION_NAMES = ["Punjab Plains", "Potohar Plateau", "Sindh Indus Plains", "Northern Highlands", "Balochistan Uplands"]


def make_image(fmt="JPEG", name="neem.jpg", size=(40, 40), noise=False):
    if noise:
        img = Image.frombytes("RGB", size, os.urandom(size[0] * size[1] * 3))
    else:
        img = Image.new("RGB", size, (90, 140, 80))
    buffer = io.BytesIO()
    img.save(buffer, fmt)
    content_type = {"JPEG": "image/jpeg", "PNG": "image/png", "GIF": "image/gif"}[fmt]
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=content_type)


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    MEDIA_ROOT=TEMP_MEDIA,
)
class ListingTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.seller = User.objects.create_user(
            "seller@basera.test", "x", full_name="Green Roots Nursery", role=User.Role.SELLER)
        self.other_seller = User.objects.create_user(
            "other@basera.test", "x", full_name="Other Nursery", role=User.Role.SELLER)
        self.buyer = User.objects.create_user(
            "buyer@basera.test", "x", full_name="Bea Buyer", role=User.Role.CUSTOMER)
        self.regions = {name: Region.objects.create(name=name) for name in REGION_NAMES}
        self.punjab = self.regions["Punjab Plains"]
        self.potohar = self.regions["Potohar Plateau"]
        self.sindh = self.regions["Sindh Indus Plains"]


class AddListingTests(ListingTestCase):
    """US-13 Create a species listing."""

    url = reverse("listing_add")

    def valid_data(self, **changes):
        data = {
            "common_name": "Neem",
            "scientific_name": "Azadirachta indica",
            "description": "A hardy evergreen tree that gives dense shade.",
            "regions": [self.punjab.pk, self.potohar.pk],
            "light_need": "Full sun",
            "water_need": "Medium",
            "soils": ["Loam"],
            "setting": "OUTDOOR",
            "ecological_roles": ["Shade & cooling", "Pollinators"],
            "price": "450",
            "stock_qty": "24",
        }
        data.update(changes)
        return {k: v for k, v in data.items() if v is not None}

    # ---------- Who can open the page ----------

    def test_logged_out_user_is_sent_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}")

    def test_customer_gets_403(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, self.valid_data()).status_code, 403)
        self.assertFalse(PlantSpecies.objects.exists())

    def test_seller_sees_the_form_with_every_region(self):
        self.client.force_login(self.seller)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "catalog/listing_form.html")
        for name in REGION_NAMES:
            self.assertContains(response, name)
        self.assertContains(response, "Publish listing")

    def test_add_a_plant_button_on_seller_home_opens_the_form(self):
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse("home")), f'href="{self.url}"')

    # ---------- Creating a listing ----------

    def test_valid_listing_is_created_under_the_seller(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, self.valid_data())
        listing = PlantSpecies.objects.get()
        self.assertRedirects(response, reverse("species_detail", args=[listing.pk]))
        self.assertEqual(listing.seller, self.seller)
        self.assertEqual(listing.common_name, "Neem")
        self.assertEqual(listing.price, Decimal("450"))
        self.assertEqual(listing.stock_qty, 24)
        self.assertEqual(listing.suitable_soils, "Loam")
        self.assertEqual(listing.ecological_role_list, ["Shade & cooling", "Pollinators"])
        self.assertEqual(set(listing.regions.all()), {self.punjab, self.potohar})
        self.assertTrue(listing.is_active)

    def test_new_listing_is_in_the_catalogue_with_a_placeholder(self):
        self.client.force_login(self.seller)
        self.client.post(self.url, self.valid_data())
        listing = PlantSpecies.objects.get()

        self.client.force_login(self.buyer)
        response = self.client.get(reverse("catalogue"))
        self.assertContains(response, "Neem")
        response = self.client.get(reverse("species_detail", args=[listing.pk]))
        self.assertContains(response, "Azadirachta indica")
        self.assertContains(response, "Rs 450")
        self.assertContains(response, "In stock · 24 available")
        self.assertContains(response, "Green Roots Nursery")
        self.assertContains(response, "catalog/img/placeholder")

    def test_stock_zero_is_allowed(self):
        self.client.force_login(self.seller)
        self.client.post(self.url, self.valid_data(stock_qty="0"))
        self.assertEqual(PlantSpecies.objects.get().stock_qty, 0)

    def test_cannot_set_seller_from_the_form(self):
        self.client.force_login(self.seller)
        self.client.post(self.url, self.valid_data(seller=self.other_seller.pk))
        self.assertEqual(PlantSpecies.objects.get().seller, self.seller)

    # ---------- Required fields ----------

    def test_required_fields_show_errors_and_save_nothing(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(PlantSpecies.objects.exists())
        for message in (
            "Please fix the highlighted fields and try again.",
            "Please enter the common name.",
            "Please enter the scientific name.",
            "Please add a description.",
            "Please choose at least one region.",
            "Please choose a light level.",
            "Please choose a water level.",
            "Please choose at least one soil.",
            "Please choose indoor, outdoor or both.",
            "Please choose at least one ecological role.",
            "Please enter a price.",
        ):
            self.assertContains(response, message)

    def test_each_suitability_attribute_is_required(self):
        self.client.force_login(self.seller)
        for field in ("regions", "light_need", "water_need", "soils", "setting", "ecological_roles"):
            with self.subTest(field=field):
                response = self.client.post(self.url, self.valid_data(**{field: None}))
                self.assertIn(field, response.context["form"].errors)
        self.assertFalse(PlantSpecies.objects.exists())

    def test_unknown_choice_values_are_rejected(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, self.valid_data(light_need="Moonlight", soils=["Lava"]))
        self.assertIn("light_need", response.context["form"].errors)
        self.assertIn("soils", response.context["form"].errors)
        self.assertFalse(PlantSpecies.objects.exists())

    def test_typed_values_are_kept_after_an_error(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, self.valid_data(price="0"))
        self.assertContains(response, 'value="Neem"')
        self.assertContains(response, 'value="Shade &amp; cooling" checked')
        self.assertContains(response, 'value="OUTDOOR" checked')

    # ---------- Price and stock ----------

    def test_price_must_be_more_than_zero(self):
        self.client.force_login(self.seller)
        for price in ("0", "-5", "0.00"):
            with self.subTest(price=price):
                response = self.client.post(self.url, self.valid_data(price=price))
                self.assertContains(response, "Price must be more than Rs 0.")
        self.assertFalse(PlantSpecies.objects.exists())

    def test_stock_cannot_be_negative(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, self.valid_data(stock_qty="-1"))
        self.assertContains(response, "Stock must be 0 or more.")
        self.assertFalse(PlantSpecies.objects.exists())

    # ---------- Photo ----------

    def test_jpg_photo_is_saved_and_shown(self):
        self.client.force_login(self.seller)
        self.client.post(self.url, self.valid_data(image=make_image("JPEG", "neem.jpg")))
        listing = PlantSpecies.objects.get()
        self.assertTrue(listing.image.name.startswith("species/neem"))
        response = self.client.get(reverse("species_detail", args=[listing.pk]))
        self.assertContains(response, listing.image.url)

    def test_png_photo_is_saved(self):
        self.client.force_login(self.seller)
        self.client.post(self.url, self.valid_data(image=make_image("PNG", "neem.png")))
        self.assertTrue(PlantSpecies.objects.get().image.name.endswith(".png"))

    def test_other_files_are_rejected(self):
        self.client.force_login(self.seller)
        files = {
            "gif": make_image("GIF", "neem.gif"),
            "text renamed to jpg": SimpleUploadedFile("neem.jpg", b"not an image", content_type="image/jpeg"),
            "png renamed to gif": make_image("PNG", "neem.gif"),
            "over 2 MB": make_image("PNG", "big.png", size=(1000, 1000), noise=True),
        }
        self.assertGreater(files["over 2 MB"].size, 2 * 1024 * 1024)
        for label, upload in files.items():
            with self.subTest(label):
                upload.seek(0)
                response = self.client.post(self.url, self.valid_data(image=upload))
                self.assertContains(response, "Please use a JPG or PNG under 2 MB.")
                self.assertContains(response, "was not added")
        self.assertFalse(PlantSpecies.objects.exists())


class EditRemoveListingTests(ListingTestCase):
    """US-14 Edit or remove a listing."""

    def setUp(self):
        super().setUp()
        self.listing = PlantSpecies.objects.create(
            seller=self.seller, common_name="Neem", scientific_name="Azadirachta indica",
            description="A hardy evergreen tree.", light_need="Full sun", water_need="Medium",
            suitable_soils="Loam", setting="OUTDOOR", ecological_role="Shade & cooling",
            price=Decimal("450"), stock_qty=24,
        )
        self.listing.regions.set([self.punjab])
        self.edit_url = reverse("listing_edit", args=[self.listing.pk])
        self.remove_url = reverse("listing_remove", args=[self.listing.pk])
        self.detail_url = reverse("species_detail", args=[self.listing.pk])

    def edit_data(self, **changes):
        data = {
            "common_name": "Neem tree",
            "scientific_name": "Azadirachta indica",
            "description": "Fast-growing shade tree.",
            "regions": [self.punjab.pk, self.sindh.pk],
            "light_need": "Partial shade",
            "water_need": "Low",
            "soils": ["Loam", "Sandy"],
            "setting": "BOTH",
            "ecological_roles": ["Medicinal"],
            "price": "500",
            "stock_qty": "10",
        }
        data.update(changes)
        return {k: v for k, v in data.items() if v is not None}

    def place_order(self, quantity=2):
        order = Order.objects.create(
            user=self.buyer, delivery_name="Bea Buyer", delivery_address="1 Mall Road",
            city="Lahore", phone="03001234567", total_amount=self.listing.price * quantity,
        )
        return OrderItem.objects.create(
            order=order, species=self.listing, quantity=quantity, unit_price=self.listing.price)

    # ---------- Edit ----------

    def test_edit_form_is_filled_with_the_saved_listing(self):
        self.client.force_login(self.seller)
        response = self.client.get(self.edit_url)
        self.assertTemplateUsed(response, "catalog/listing_form.html")
        self.assertContains(response, "Edit Neem")
        self.assertContains(response, 'value="Neem"')
        self.assertContains(response, 'value="450"')
        self.assertContains(response, 'value="24"')
        self.assertContains(response, 'value="Full sun" checked')
        self.assertContains(response, 'value="Loam" checked')
        self.assertContains(response, f'value="{self.punjab.pk}" checked')
        self.assertContains(response, 'value="Shade &amp; cooling" checked')
        self.assertContains(response, "Save changes")
        self.assertContains(response, "Remove listing")

    def test_changes_show_to_buyers_straight_away(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.edit_url, self.edit_data())
        self.assertRedirects(response, self.detail_url)

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.common_name, "Neem tree")
        self.assertEqual(self.listing.price, Decimal("500"))
        self.assertEqual(self.listing.soil_list, ["Loam", "Sandy"])
        self.assertEqual(set(self.listing.regions.all()), {self.punjab, self.sindh})
        self.assertEqual(self.listing.seller, self.seller)

        self.client.force_login(self.buyer)
        response = self.client.get(self.detail_url)
        self.assertContains(response, "Neem tree")
        self.assertContains(response, "Rs 500")
        self.assertContains(response, "In stock · 10 available")
        self.assertContains(self.client.get(reverse("catalogue")), "Neem tree")

    def test_edit_uses_the_same_rules_as_add(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.edit_url, self.edit_data(price="0", regions=None, stock_qty="-1"))
        self.assertContains(response, "Price must be more than Rs 0.")
        self.assertContains(response, "Please choose at least one region.")
        self.assertContains(response, "Stock must be 0 or more.")
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.common_name, "Neem")
        self.assertEqual(self.listing.price, Decimal("450"))

    def test_photo_is_kept_unless_a_new_one_is_uploaded(self):
        self.client.force_login(self.seller)
        self.client.post(self.edit_url, self.edit_data(image=make_image("JPEG", "neem.jpg")))
        self.listing.refresh_from_db()
        first_photo = self.listing.image.name
        self.assertTrue(first_photo)

        self.client.post(self.edit_url, self.edit_data(common_name="Neem again"))
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.image.name, first_photo)
        self.assertContains(self.client.get(self.edit_url), "Drag a new photo here to replace it.")

        self.client.post(self.edit_url, self.edit_data(image=make_image("GIF", "neem.gif")))
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.image.name, first_photo)

    def test_a_replaced_photo_leaves_the_database(self):
        self.client.force_login(self.seller)
        self.client.post(self.edit_url, self.edit_data(image=make_image("JPEG", "neem.jpg")))
        self.listing.refresh_from_db()
        first = self.listing.image.name
        self.assertEqual(self.client.get(self.listing.image.url).status_code, 200)

        self.client.post(self.edit_url, self.edit_data(image=make_image("JPEG", "neem.jpg")))
        self.listing.refresh_from_db()
        self.assertNotEqual(self.listing.image.name, first)  # a new address, so no stale cache
        self.assertEqual(list(StoredFile.objects.values_list("name", flat=True)), [self.listing.image.name])

    def test_a_photo_another_plant_uses_is_not_deleted(self):
        self.client.force_login(self.seller)
        self.client.post(self.edit_url, self.edit_data(image=make_image("JPEG", "neem.jpg")))
        self.listing.refresh_from_db()
        shared = self.listing.image.name
        PlantSpecies.objects.create(
            seller=self.seller, common_name="Copy", scientific_name="Copy", price=1, image=shared,
            light_need="Full sun", water_need="Low", suitable_soils="Loam", setting="BOTH")
        self.client.post(self.edit_url, self.edit_data(image=make_image("JPEG", "other.jpg")))
        self.assertTrue(StoredFile.objects.filter(name=shared).exists())

    def test_seller_field_cannot_be_changed(self):
        self.client.force_login(self.seller)
        self.client.post(self.edit_url, self.edit_data(seller=self.other_seller.pk))
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.seller, self.seller)

    # ---------- Who can edit or remove ----------

    def test_another_sellers_listing_gives_403_and_changes_nothing(self):
        self.client.force_login(self.other_seller)
        for url in (self.edit_url, self.remove_url):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(self.edit_url, self.edit_data()).status_code, 403)
        self.assertEqual(self.client.post(self.remove_url).status_code, 403)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.common_name, "Neem")
        self.assertFalse(self.listing.is_removed)

    def test_customers_get_403(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(self.edit_url).status_code, 403)
        self.assertEqual(self.client.post(self.remove_url).status_code, 403)
        self.listing.refresh_from_db()
        self.assertFalse(self.listing.is_removed)

    def test_logged_out_user_is_sent_to_login(self):
        self.assertRedirects(self.client.get(self.edit_url), f"{reverse('login')}?next={self.edit_url}")

    def test_owner_sees_edit_and_remove_on_the_plant_page(self):
        self.client.force_login(self.seller)
        response = self.client.get(self.detail_url)
        self.assertContains(response, self.edit_url)
        self.assertContains(response, self.remove_url)
        for user in (self.other_seller, self.buyer):
            self.client.force_login(user)
            self.assertNotContains(self.client.get(self.detail_url), self.edit_url)

    def test_update_link_on_seller_home_opens_the_edit_page(self):
        self.listing.stock_qty = 1  # low stock, so it shows in "A little stock check"
        self.listing.save()
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse("home")), self.edit_url)

    # ---------- Remove ----------

    def test_remove_asks_for_confirmation_first(self):
        self.client.force_login(self.seller)
        response = self.client.get(self.remove_url)
        self.assertContains(response, "Remove Neem?")
        self.assertContains(response, "Keep it")
        self.listing.refresh_from_db()
        self.assertFalse(self.listing.is_removed)

    def test_remove_is_a_soft_delete_hidden_everywhere(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.remove_url)
        self.assertRedirects(response, reverse("seller_listings"))  # back to My plants (US-16)

        self.listing.refresh_from_db()
        self.assertTrue(PlantSpecies.objects.filter(pk=self.listing.pk).exists())  # row kept
        self.assertTrue(self.listing.is_removed)
        self.assertIsNotNone(self.listing.removed_at)
        # Catalogue, search, plant page and matching all use visible_species().
        self.assertNotIn(self.listing, visible_species())
        self.assertEqual(self.client.get(self.detail_url).status_code, 404)
        self.assertEqual(self.client.get(self.edit_url).status_code, 404)
        self.client.force_login(self.buyer)
        self.assertNotContains(self.client.get(reverse("catalogue"), {"q": "Neem"}), "Azadirachta indica")
        self.assertEqual(self.client.get(self.detail_url).status_code, 404)

    def test_removed_plant_leaves_the_seller_home(self):
        self.listing.stock_qty = 1
        self.listing.save()
        self.listing.remove()
        self.client.force_login(self.seller)
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, self.edit_url)
        self.assertEqual(response.context["active_count"], 0)

    def test_remove_takes_it_out_of_carts(self):
        CartItem.objects.create(user=self.buyer, species=self.listing, quantity=1)
        self.client.force_login(self.seller)
        self.client.post(self.remove_url)
        self.assertFalse(CartItem.objects.filter(species=self.listing).exists())

    # ---------- Past orders ----------

    def test_past_orders_keep_name_and_price_after_edit_and_remove(self):
        item = self.place_order()
        self.assertEqual(item.species_name, "Neem")
        self.assertEqual(item.unit_price, Decimal("450"))

        self.client.force_login(self.seller)
        self.client.post(self.edit_url, self.edit_data(common_name="Renamed", price="999"))
        # The seller's "Orders that need you" list still shows the old name.
        self.assertContains(self.client.get(reverse("home")), "Neem × 2")
        self.client.post(self.remove_url)

        item.refresh_from_db()
        self.assertEqual(item.species_name, "Neem")
        self.assertEqual(item.unit_price, Decimal("450"))
        self.assertEqual(item.species_id, self.listing.pk)
        self.assertEqual(str(item), f"2 x Neem (order #{item.order_id})")
