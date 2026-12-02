"""Low Stock Notification for Sellers.

AC1 Alert sent when stock drops below 5.
AC2 No duplicate alerts while stock stays below 5.
AC3 New alert after restock (5+) and a later drop.
AC4 The notification includes product, stock count, threshold and a link.
AC5 Each product alerts independently.
AC6 Respects the seller's notification preferences.
DoD: threshold configurable; de-dup and re-arm logic tested.
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.models import PlantSpecies
from orders.models import CartItem

from .low_stock import check_low_stock
from .models import Notification, NotificationSettings

User = get_user_model()
FAST = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
                         SITE_URL="https://basera.test")


def make_species(seller, name, stock=10, **overrides):
    data = dict(
        seller=seller, common_name=name, scientific_name=f"{name} indica", description="A test plant.",
        light_need="Full sun", water_need="Low", suitable_soils="Loam", setting="OUTDOOR",
        ecological_role="Food", price=Decimal("450"), stock_qty=stock,
    )
    data.update(overrides)
    return PlantSpecies.objects.create(**data)


class LowStockTestCase(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user(
            "greenroots@example.com", "x", full_name="Green Roots Nursery", role=User.Role.SELLER)
        self.jand = make_species(self.seller, "Jand", stock=6)

    def set_stock(self, listing, qty):
        """Change stock like an order or the seller would, then run the check (and send emails)."""
        PlantSpecies.objects.filter(pk=listing.pk).update(stock_qty=qty)
        with self.captureOnCommitCallbacks(execute=True):
            check_low_stock([listing.pk])
        listing.refresh_from_db()

    def alerts(self, listing=None):
        notes = Notification.objects.filter(user=self.seller)
        return notes.filter(species=listing) if listing else notes


@FAST
class LowStockRuleTests(LowStockTestCase):
    # AC1
    def test_alert_when_stock_drops_below_five(self):
        self.set_stock(self.jand, 5)
        self.assertEqual(self.alerts().count(), 0)  # 5 is not below 5
        self.assertEqual(len(mail.outbox), 0)

        self.set_stock(self.jand, 4)
        self.assertEqual(self.alerts().count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(self.jand.low_stock_alerted)

    # AC2
    def test_no_duplicate_alerts_while_it_stays_low(self):
        for qty in (4, 3, 2, 1, 0, 3):
            self.set_stock(self.jand, qty)
        self.assertEqual(self.alerts().count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    # AC3
    def test_restock_re_arms_and_the_next_drop_alerts_again(self):
        self.set_stock(self.jand, 4)
        self.set_stock(self.jand, 5)  # restocked to the level
        self.assertFalse(self.jand.low_stock_alerted)
        self.assertEqual(self.alerts().count(), 1)
        self.set_stock(self.jand, 2)
        self.assertEqual(self.alerts().count(), 2)
        self.assertEqual(len(mail.outbox), 2)

    def test_restock_that_stays_below_the_level_does_not_re_arm(self):
        self.set_stock(self.jand, 2)
        self.set_stock(self.jand, 4)  # more, but still below 5
        self.set_stock(self.jand, 3)
        self.assertEqual(self.alerts().count(), 1)

    # AC4
    def test_in_app_alert_has_product_stock_level_and_link(self):
        self.set_stock(self.jand, 4)
        note = self.alerts().get()
        self.assertEqual((note.species, note.species_name, note.stock_qty, note.threshold), (self.jand, "Jand", 4, 5))
        self.assertEqual(note.title, "Jand is running low")
        self.assertTrue(note.is_unread)

    def test_email_has_product_stock_level_and_link(self):
        self.set_stock(self.jand, 4)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["greenroots@example.com"])
        self.assertEqual(email.subject, "Low stock: Jand (4 left)")
        html = email.alternatives[0][0]
        for body in (email.body, html):
            self.assertIn("Jand (Jand indica)", body)
            self.assertIn("Stock left", body)
            self.assertIn("4", body)
            self.assertIn("Low-stock level", body)
            self.assertIn("https://basera.test/seller/listings/?q=Jand", body)
            self.assertIn("https://basera.test/seller/notifications/", body)
        self.assertIn("Restock Jand", html)

    # AC5
    def test_each_product_alerts_on_its_own(self):
        tulsi = make_species(self.seller, "Tulsi", stock=8)
        self.set_stock(self.jand, 4)
        self.assertEqual(self.alerts(tulsi).count(), 0)
        self.set_stock(tulsi, 3)
        self.assertEqual(self.alerts(tulsi).count(), 1)
        self.assertEqual(self.alerts(self.jand).count(), 1)
        # Restocking one plant doesn't re-arm the other.
        self.set_stock(tulsi, 9)
        self.set_stock(self.jand, 1)
        self.assertEqual(self.alerts(self.jand).count(), 1)

    def test_other_sellers_get_their_own_alerts_only(self):
        other = User.objects.create_user("other@example.com", "x", full_name="Other Nursery", role=User.Role.SELLER)
        theirs = make_species(other, "Ber", stock=6)
        self.set_stock(theirs, 1)
        self.assertEqual(self.alerts().count(), 0)
        self.assertEqual(Notification.objects.filter(user=other).count(), 1)
        self.assertEqual(mail.outbox[0].to, ["other@example.com"])

    def test_removed_or_paused_plants_never_alert(self):
        self.jand.remove()
        self.set_stock(self.jand, 1)
        paused = make_species(self.seller, "Kachnar", stock=8, is_active=False)
        self.set_stock(paused, 1)
        self.assertEqual(self.alerts().count(), 0)


@FAST
class PreferencesTests(LowStockTestCase):
    """AC6 and the configurable threshold."""

    def prefs(self, **values):
        NotificationSettings.objects.update_or_create(user=self.seller, defaults=values)

    def test_alerts_turned_off_send_nothing(self):
        self.prefs(low_stock_enabled=False)
        self.set_stock(self.jand, 2)
        self.assertEqual(self.alerts().count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_email_only(self):
        self.prefs(by_email=True, in_app=False)
        self.set_stock(self.jand, 2)
        self.assertEqual(self.alerts().count(), 0)
        self.assertEqual(len(mail.outbox), 1)

    def test_in_app_only(self):
        self.prefs(by_email=False, in_app=True)
        self.set_stock(self.jand, 2)
        self.assertEqual(self.alerts().count(), 1)
        self.assertEqual(len(mail.outbox), 0)

    def test_threshold_is_configurable(self):
        self.prefs(low_stock_threshold=10)
        self.set_stock(self.jand, 9)
        note = self.alerts().get()
        self.assertEqual(note.threshold, 10)
        self.assertIn("Low-stock level: 10", mail.outbox[0].body)

    def test_defaults_are_on_both_channels_and_five(self):
        prefs = NotificationSettings.for_user(self.seller)
        self.assertEqual((prefs.low_stock_enabled, prefs.by_email, prefs.in_app, prefs.low_stock_threshold),
                         (True, True, True, 5))


@FAST
class TriggerTests(LowStockTestCase):
    """Every way stock goes down runs the check."""

    def test_the_sellers_minus_button(self):
        self.client.force_login(self.seller)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("listing_stock", args=[self.jand.pk]), {"step": "down"})  # 6 -> 5
            self.client.post(reverse("listing_stock", args=[self.jand.pk]), {"step": "down"})  # 5 -> 4
        self.assertEqual(self.alerts().count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_an_order(self):
        buyer = User.objects.create_user("buyer@example.com", "x", full_name="Bea Buyer")
        CartItem.objects.create(user=buyer, species=self.jand, quantity=3)
        self.client.force_login(buyer)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("checkout"), {"delivery_name": "Bea Buyer", "delivery_address": "1 Mall Road",
                                                   "city": "Lahore", "phone": "0300 1234567"})
        self.jand.refresh_from_db()
        self.assertEqual(self.jand.stock_qty, 3)
        self.assertEqual(self.alerts().count(), 1)
        # The buyer's confirmation email (US-22) is in the outbox too.
        self.assertIn(["greenroots@example.com"], [m.to for m in mail.outbox])

    def test_the_edit_form(self):
        self.client.force_login(self.seller)
        region = self.jand.regions.model.objects.create(name="Punjab Plains")
        self.client.post(reverse("listing_edit", args=[self.jand.pk]), {
            "common_name": "Jand", "scientific_name": "Prosopis cineraria", "description": "Desert tree.",
            "regions": [region.pk], "light_need": "Full sun", "water_need": "Low", "soils": ["Sandy"],
            "setting": "OUTDOOR", "ecological_roles": ["Shade & cooling"], "price": "550", "stock_qty": "2",
        })
        self.assertEqual(self.alerts().count(), 1)


@FAST
class SettingsPageTests(LowStockTestCase):
    url = reverse("notification_settings")

    def test_customers_get_403(self):
        buyer = User.objects.create_user("buyer@example.com", "x", full_name="Bea Buyer")
        self.client.force_login(buyer)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_shows_the_defaults(self):
        self.client.force_login(self.seller)
        response = self.client.get(self.url)
        self.assertContains(response, 'name="low_stock_threshold" id="id_low_stock_threshold" min="1" max="50"')
        self.assertContains(response, 'value="5"')
        self.assertContains(response, "To greenroots@example.com")

    def test_saving_settings(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, {"low_stock_enabled": "on", "in_app": "on", "low_stock_threshold": "8"})
        self.assertRedirects(response, self.url)
        prefs = NotificationSettings.objects.get(user=self.seller)
        self.assertEqual((prefs.low_stock_enabled, prefs.by_email, prefs.in_app, prefs.low_stock_threshold),
                         (True, False, True, 8))

    def test_threshold_must_be_1_to_50(self):
        self.client.force_login(self.seller)
        for value in ("0", "51", "abc", ""):
            with self.subTest(value=value):
                response = self.client.post(self.url, {"low_stock_enabled": "on", "in_app": "on",
                                                       "low_stock_threshold": value})
                self.assertContains(response, "Please enter a whole number from 1 to 50.")
        self.assertFalse(NotificationSettings.objects.exists())

    def test_alerts_on_needs_a_channel(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, {"low_stock_enabled": "on", "low_stock_threshold": "5"})
        self.assertContains(response, "Choose email, in-app or both")

    def test_turning_everything_off_is_allowed(self):
        self.client.force_login(self.seller)
        self.client.post(self.url, {"low_stock_threshold": "5"})
        self.assertFalse(NotificationSettings.objects.get(user=self.seller).low_stock_enabled)

    def test_lowering_the_level_re_arms_plants_now_above_it(self):
        self.set_stock(self.jand, 4)
        self.client.force_login(self.seller)
        self.client.post(self.url, {"low_stock_enabled": "on", "in_app": "on", "low_stock_threshold": "3"})
        self.jand.refresh_from_db()
        self.assertFalse(self.jand.low_stock_alerted)
        self.set_stock(self.jand, 2)  # drops below the new level of 3
        self.assertEqual(self.alerts().count(), 2)


@FAST
class BellTests(LowStockTestCase):
    def test_bell_shows_unread_alerts_in_the_seller_header(self):
        self.set_stock(self.jand, 4)
        self.client.force_login(self.seller)
        response = self.client.get(reverse("seller_listings"))
        self.assertContains(response, 'aria-label="Notifications, 1 unread"')
        self.assertContains(response, "Jand is running low")
        self.assertContains(response, "4 left. Your low-stock level is 5.")
        self.assertContains(response, "below your low-stock level of 5: Jand (4 left)")

    def test_opening_an_alert_marks_it_read_and_opens_the_plant(self):
        self.set_stock(self.jand, 4)
        note = self.alerts().get()
        self.client.force_login(self.seller)
        response = self.client.get(reverse("notification_open", args=[note.pk]))
        self.assertRedirects(response, reverse("seller_listings") + "?q=Jand")
        note.refresh_from_db()
        self.assertFalse(note.is_unread)

    def test_mark_all_read(self):
        tulsi = make_species(self.seller, "Tulsi", stock=8)
        self.set_stock(self.jand, 4)
        self.set_stock(tulsi, 3)
        self.client.force_login(self.seller)
        self.client.post(reverse("notifications_read_all"), {"next": reverse("seller_listings")})
        self.assertFalse(self.alerts().filter(read_at__isnull=True).exists())
        self.assertNotContains(self.client.get(reverse("seller_listings")), "unread")

    def test_someone_elses_alert_is_a_404(self):
        self.set_stock(self.jand, 4)
        other = User.objects.create_user("other@example.com", "x", full_name="Other Nursery", role=User.Role.SELLER)
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("notification_open", args=[self.alerts().get().pk])).status_code, 404)

    def test_customers_have_no_bell(self):
        buyer = User.objects.create_user("buyer@example.com", "x", full_name="Bea Buyer")
        self.client.force_login(buyer)
        self.assertNotContains(self.client.get(reverse("catalogue")), "bt-bell")
