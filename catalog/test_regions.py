"""US-17 Manage regions: admins add, edit and delete regions in the Django admin."""

from io import StringIO

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from catalog.forms import ListingForm
from catalog.models import City, PlantSpecies, Region, SpeciesRegion
from growprofiles.forms import GrowProfileForm
from growprofiles.models import GrowProfile

FAST = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])


def make_plant(seller, name="Neem"):
    return PlantSpecies.objects.create(
        seller=seller, common_name=name, scientific_name=f"{name} indica", light_need="Full sun",
        water_need="Low", suitable_soils="Loam", setting="OUTDOOR", price=100, stock_qty=1)


def make_profile(user, region):
    return GrowProfile.objects.create(
        user=user, region=region, name="Backyard", space_type="Garden", sunlight="Full sun",
        soil_type="Loam", water_availability="Low", purpose="Shade & cooling")


@FAST
class RegionAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin@example.com", "x", full_name="Ada")
        self.seller = User.objects.create_user("s@example.com", "x", full_name="Sam", role=User.Role.SELLER)
        self.customer = User.objects.create_user("c@example.com", "x", full_name="Cy")
        self.region = Region.objects.create(name="Punjab Plains")
        self.client.force_login(self.admin)

    def post_region(self, url, name):
        return self.client.post(url, {"name": name, "description": "", "climate_zone": "Arid"})

    def delete(self, region):
        return self.client.post(reverse("admin:catalog_region_delete", args=[region.pk]), {"post": "yes"})

    def bulk_delete(self, *regions):
        return self.client.post(reverse("admin:catalog_region_changelist"), {
            "action": "delete_selected", "_selected_action": [r.pk for r in regions], "post": "yes"})

    def test_an_added_region_appears_in_the_profile_and_listing_forms(self):
        response = self.post_region(reverse("admin:catalog_region_add"), "Thar Desert")
        self.assertEqual(response.status_code, 302)
        region = Region.objects.get(name="Thar Desert")
        self.assertIn(region, ListingForm().fields["regions"].queryset)
        # Customers pick a city, so the new zone shows up there once it has one.
        city = City.objects.create(name="Mithi", province="SINDH", region=region)
        self.assertIn(city, GrowProfileForm().fields["city"].queryset)
        self.client.force_login(self.customer)
        self.assertContains(self.client.get(reverse("grow_profile_new")), "Mithi — Thar Desert")
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse("listing_add")), "Thar Desert")

    def test_an_edited_name_replaces_the_old_one(self):
        url = reverse("admin:catalog_region_change", args=[self.region.pk])
        self.assertEqual(self.post_region(url, "Central Plains").status_code, 302)
        self.client.force_login(self.customer)
        page = self.client.get(reverse("grow_profile_new"))
        self.assertContains(page, "Central Plains")
        self.assertNotContains(page, "Punjab Plains")

    def test_a_region_can_be_saved_with_only_its_capitals_changed(self):
        url = reverse("admin:catalog_region_change", args=[self.region.pk])
        self.assertEqual(self.post_region(url, "PUNJAB PLAINS").status_code, 302)

    def test_a_blank_or_already_used_name_is_not_saved(self):
        add = reverse("admin:catalog_region_add")
        for name, message in (("", "This field is required"),
                              ("Punjab Plains", "already"),
                              ("  punjab plains ", "There is already a region with this name.")):
            with self.subTest(name=name):
                self.assertContains(self.post_region(add, name), message)
        self.assertEqual(Region.objects.count(), 1)

    def test_the_database_rejects_the_same_name_in_another_letter_case(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Region.objects.create(name="punjab plains")

    def test_a_region_used_by_a_grow_profile_cannot_be_deleted(self):
        make_profile(self.admin, self.region)
        response = self.delete(self.region)
        self.assertContains(response, "protected related")
        self.assertContains(response, "Backyard")
        self.assertTrue(Region.objects.filter(pk=self.region.pk).exists())

    def test_a_region_used_by_a_plant_cannot_be_deleted(self):
        SpeciesRegion.objects.create(species=make_plant(self.seller), region=self.region)
        response = self.delete(self.region)
        self.assertContains(response, "protected related")
        self.assertContains(response, "Neem in Punjab Plains")
        self.assertTrue(Region.objects.filter(pk=self.region.pk).exists())
        self.assertEqual(SpeciesRegion.objects.count(), 1)
        with self.assertRaises(ProtectedError):
            self.region.delete()

    def test_a_removed_plant_still_protects_its_region(self):
        plant = make_plant(self.seller)
        SpeciesRegion.objects.create(species=plant, region=self.region)
        plant.remove()
        self.assertContains(self.delete(self.region), "protected related")
        self.assertTrue(Region.objects.filter(pk=self.region.pk).exists())

    def test_deleting_several_regions_deletes_none_if_one_is_in_use(self):
        unused = Region.objects.create(name="Thar Desert")
        SpeciesRegion.objects.create(species=make_plant(self.seller), region=self.region)
        self.assertContains(self.bulk_delete(self.region, unused), "protected related")
        self.assertEqual(Region.objects.count(), 2)

    def test_an_unused_region_can_be_deleted(self):
        self.assertEqual(self.delete(self.region).status_code, 302)
        self.assertFalse(Region.objects.exists())

    def test_deleting_a_plant_still_works_and_frees_its_region(self):
        plant = make_plant(self.seller)
        SpeciesRegion.objects.create(species=plant, region=self.region)
        plant.delete()
        self.assertEqual(self.delete(self.region).status_code, 302)

    def test_customers_and_sellers_cannot_manage_regions(self):
        for user in (self.customer, self.seller):
            self.client.force_login(user)
            with self.subTest(role=user.role):
                self.post_region(reverse("admin:catalog_region_add"), "Thar Desert")
                self.delete(self.region)
                self.assertEqual(list(Region.objects.values_list("name", flat=True)), ["Punjab Plains"])


@FAST
class RegionsSurviveSeedingTests(TestCase):
    """Every deploy runs seed_catalog; it must not undo what an admin or seller did."""

    def setUp(self):
        self.seed()

    def seed(self):
        call_command("seed_catalog", stdout=StringIO())

    def test_a_renamed_starter_region_does_not_come_back(self):
        region = Region.objects.get(name="Punjab Plains")
        linked = region.species.count()
        region.name = "Central Plains"
        region.save()
        self.seed()
        self.assertEqual(Region.objects.count(), 5)
        self.assertFalse(Region.objects.filter(name="Punjab Plains").exists())
        self.assertEqual(region.species.count(), linked)

    def test_a_deleted_unused_starter_region_does_not_come_back(self):
        region = Region.objects.get(name="Balochistan Uplands")
        region.species_regions.all().delete()
        region.cities.all().delete()  # a zone with cities can't be deleted
        region.delete()
        self.seed()
        self.assertFalse(Region.objects.filter(name="Balochistan Uplands").exists())

    def test_a_region_removed_from_a_plant_stays_removed(self):
        plant = PlantSpecies.objects.get(common_name="Neem")
        plant.species_regions.filter(region__name="Punjab Plains").delete()
        self.seed()
        self.assertNotIn("Punjab Plains", plant.regions.values_list("name", flat=True))

    def test_a_new_starter_plant_skips_a_renamed_region(self):
        Region.objects.filter(name="Punjab Plains").update(name="Central Plains")
        PlantSpecies.objects.get(common_name="Neem").delete()
        self.seed()
        plant = PlantSpecies.objects.get(common_name="Neem")
        self.assertEqual(set(plant.regions.values_list("name", flat=True)),
                         {"Potohar Plateau", "Sindh Indus Plains"})
