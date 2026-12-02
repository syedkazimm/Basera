"""Undo after removing a cart line or a plant listing."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.tests import FAST_HASHERS

from .models import CartItem
from .test_checkout import make_species

User = get_user_model()


@FAST_HASHERS
class CartUndoTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user("s@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.customer = User.objects.create_user("c@basera.test", "x", full_name="Ana Khan")
        self.neem = make_species(self.seller, "Neem")
        CartItem.objects.create(user=self.customer, species=self.neem, quantity=3)
        self.client.force_login(self.customer)
        self.restore = reverse("cart_restore", args=[self.neem.pk]) + "?quantity=3"

    def quantity(self):
        return CartItem.objects.get(user=self.customer, species=self.neem).quantity

    def test_remove_offers_undo_with_and_without_javascript(self):
        for headers in ({}, {"HTTP_HX_REQUEST": "true"}):
            with self.subTest(headers=headers):
                CartItem.objects.get_or_create(user=self.customer, species=self.neem, defaults={"quantity": 3})
                response = self.client.post(reverse("cart_remove", args=[self.neem.pk]), follow=True, **headers)
                self.assertContains(response, self.restore)
                self.assertContains(response, ">Undo</button>")

    def test_undo_restores_the_same_quantity_once(self):
        self.client.post(reverse("cart_remove", args=[self.neem.pk]))
        self.client.post(self.restore)
        self.client.post(self.restore)
        self.assertEqual(self.quantity(), 3)

    def test_undo_never_exceeds_stock(self):
        CartItem.objects.all().delete()
        self.neem.stock_qty = 2
        self.neem.save(update_fields=["stock_qty"])
        self.client.post(self.restore)
        self.assertEqual(self.quantity(), 2)


@FAST_HASHERS
class ListingUndoTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user("s@basera.test", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.rival = User.objects.create_user("r@basera.test", "x", full_name="Rita Rival", role=User.Role.SELLER)
        self.neem = make_species(self.seller, "Neem")
        self.url = reverse("listing_restore", args=[self.neem.pk])
        self.client.force_login(self.seller)

    def removed(self):
        self.neem.refresh_from_db()
        return self.neem.is_removed

    def test_remove_offers_undo_and_undo_restores_the_plant(self):
        response = self.client.post(reverse("listing_remove", args=[self.neem.pk]), follow=True)
        self.assertContains(response, f'action="{self.url}"')
        self.client.post(self.url)
        self.assertFalse(self.removed())
        self.assertIsNone(self.neem.removed_at)

    def test_only_the_owner_can_undo(self):
        self.neem.remove()
        self.client.force_login(self.rival)
        self.assertEqual(self.client.post(self.url).status_code, 403)
        self.assertTrue(self.removed())

    def test_undo_needs_a_post(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
