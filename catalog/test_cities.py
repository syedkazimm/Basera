"""Regions people can relate to: customers pick their city, and the city decides
the ecological zone (Region) that matching uses."""

from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from growprofiles.models import GrowProfile
from matching.services import candidates

from .models import City, PlantSpecies, Region

FAST = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
VALID = {"name": "Backyard", "space_type": "OUTDOOR", "sunlight": "FULL_SUN", "soil_type": "LOAM",
         "water_availability": "MEDIUM", "purpose": "SHADE_COOLING"}


@FAST
class CityListTests(TestCase):
    def setUp(self):
        call_command("seed_catalog", stdout=StringIO())

    def zone_of(self, city):
        return City.objects.get(name=city).region.name

    def test_seeding_adds_the_city_list(self):
        self.assertEqual(City.objects.count(), 48)
        for city, zone in (
            ("Lahore", "Punjab Plains"), ("Multan", "Punjab Plains"), ("Rawalpindi", "Potohar Plateau"),
            ("Islamabad", "Potohar Plateau"), ("Peshawar", "Potohar Plateau"), ("Karachi", "Sindh Indus Plains"),
            ("Mithi", "Sindh Indus Plains"), ("Abbottabad", "Northern Highlands"), ("Gilgit", "Northern Highlands"),
            ("Quetta", "Balochistan Uplands"),
        ):
            with self.subTest(city=city):
                self.assertEqual(self.zone_of(city), zone)

    def test_every_zone_has_cities_and_examples_are_the_best_known(self):
        for region in Region.objects.all():
            with self.subTest(region=region.name):
                self.assertGreater(region.cities.count(), 0)
        self.assertEqual(Region.objects.get(name="Punjab Plains").example_cities(), "Lahore, Faisalabad, Multan")
        self.assertEqual(Region.objects.get(name="Potohar Plateau").example_cities(), "Islamabad, Rawalpindi, Peshawar")

    def test_seeding_twice_adds_nothing(self):
        call_command("seed_catalog", stdout=StringIO())
        self.assertEqual(City.objects.count(), 48)

    def test_label_shows_city_and_zone(self):
        self.assertEqual(City.objects.get(name="Rawalpindi").label, "Rawalpindi · Potohar Plateau")


@FAST
class CityRulesTests(TestCase):
    def setUp(self):
        self.region = Region.objects.create(name="Punjab Plains")
        self.city = City.objects.create(name="Lahore", province="PUNJAB", region=self.region)

    def test_city_names_are_unique_in_any_letter_case(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            City.objects.create(name="LAHORE", province="PUNJAB", region=self.region)

    def test_a_city_in_use_cannot_be_deleted(self):
        user = User.objects.create_user("ana@example.com", "x", full_name="Ana Khan")
        GrowProfile.objects.create(user=user, region=self.region, city=self.city, **VALID)
        with self.assertRaises(ProtectedError):
            self.city.delete()

    def test_a_zone_with_cities_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError):
            self.region.delete()


@FAST
class PickYourCityTests(TestCase):
    """Customers choose a city; matching uses the zone behind it."""

    def setUp(self):
        self.potohar = Region.objects.create(name="Potohar Plateau")
        self.sindh = Region.objects.create(name="Sindh Indus Plains")
        self.rawalpindi = City.objects.create(name="Rawalpindi", province="PUNJAB", region=self.potohar)
        self.customer = User.objects.create_user("ana@example.com", "x", full_name="Ana Khan")
        seller = User.objects.create_user("s@example.com", "x", full_name="Sam Seller", role=User.Role.SELLER)
        self.phulai = PlantSpecies.objects.create(
            seller=seller, common_name="Phulai", scientific_name="Acacia modesta", description="x",
            light_need="Full sun", water_need="Low", suitable_soils="Loam", setting="OUTDOOR",
            ecological_role="Shade & cooling", price=Decimal("300"), stock_qty=5)
        self.phulai.regions.set([self.potohar])
        self.client.force_login(self.customer)

    def test_choosing_a_city_saves_its_zone_and_matches_its_native_plants(self):
        self.client.post(reverse("grow_profile_new"), {**VALID, "city": self.rawalpindi.pk})
        profile = GrowProfile.objects.get()
        self.assertEqual((profile.city, profile.region), (self.rawalpindi, self.potohar))
        self.assertIn(self.phulai, candidates(profile))

    def test_profile_and_matches_show_the_city_with_its_zone(self):
        self.client.post(reverse("grow_profile_new"), {**VALID, "city": self.rawalpindi.pk})
        profile = GrowProfile.objects.get()
        self.assertContains(self.client.get(reverse("grow_profiles")), "Rawalpindi · Potohar Plateau")
        self.assertContains(self.client.get(reverse("match_profile", args=[profile.pk])), "Rawalpindi · Potohar Plateau")

    def test_a_city_can_only_be_one_from_the_list(self):
        self.client.post(reverse("grow_profile_new"), {**VALID, "city": "Lahore"})
        self.assertFalse(GrowProfile.objects.exists())


@FAST
class ZonesShowTheirCitiesTests(TestCase):
    def setUp(self):
        call_command("seed_catalog", stdout=StringIO())

    def test_sellers_see_familiar_cities_under_each_zone(self):
        seller = User.objects.filter(role=User.Role.SELLER).first()
        self.client.force_login(seller)
        page = self.client.get(reverse("listing_add"))
        self.assertContains(page, '<span class="bt-pill-choice__hint">Lahore, Faisalabad, Multan</span>', html=True)
        self.assertContains(page, '<span class="bt-pill-choice__hint">Karachi, Hyderabad, Sukkur</span>', html=True)

    def test_plant_pages_show_cities_next_to_native_to(self):
        neem = PlantSpecies.objects.get(common_name="Neem")
        page = self.client.get(reverse("species_detail", args=[neem.pk]))
        self.assertContains(page, "Punjab Plains (Lahore, Faisalabad, Multan)")
