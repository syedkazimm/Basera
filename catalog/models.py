"""
Catalog: the ERD's Region, PlantSpecies (Listing) and SpeciesRegion entities
(docs/database/erd_transcription.md).
"""

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.templatetags.static import static
from django.utils import timezone


class StoredFile(models.Model):
    """An uploaded file (a plant photo) kept in the database: see catalog/storage.py."""

    name = models.CharField(max_length=255, unique=True)
    content = models.BinaryField()
    size = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Region(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    climate_zone = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            # US-17: "Punjab Plains" and "punjab plains" are the same region.
            models.UniqueConstraint(
                Lower("name"),
                name="catalog_region_name_unique_ci",
                violation_error_message="There is already a region with this name.",
            ),
        ]

    def __str__(self):
        return self.name

    def example_cities(self, limit=3):
        """A few familiar cities in this zone, e.g. "Lahore, Faisalabad, Multan"."""
        names = [c.name for c in sorted(self.cities.all(), key=lambda c: (c.rank, c.name))][:limit]
        return ", ".join(names)


class City(models.Model):
    """A city or district people know, linked to the ecological zone it lies in.

    People pick their city ("Rawalpindi"); matching still works on the zone
    behind it ("Potohar Plateau"). The list comes from catalog/seed_data.py.
    """

    class Province(models.TextChoices):
        PUNJAB = "PUNJAB", "Punjab"
        SINDH = "SINDH", "Sindh"
        KP = "KP", "Khyber Pakhtunkhwa"
        BALOCHISTAN = "BALOCHISTAN", "Balochistan"
        ISLAMABAD = "ISLAMABAD", "Islamabad Capital Territory"
        GB = "GB", "Gilgit-Baltistan"
        AJK = "AJK", "Azad Jammu and Kashmir"

    name = models.CharField(max_length=100)
    province = models.CharField(max_length=20, choices=Province.choices)
    # PROTECT: a zone that still has cities can't be deleted by accident.
    region = models.ForeignKey(Region, on_delete=models.PROTECT, related_name="cities")
    # Bigger, better-known cities first in "example" lists (Lahore before Kasur).
    rank = models.PositiveSmallIntegerField(default=100)

    class Meta:
        verbose_name_plural = "cities"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="catalog_city_name_unique_ci",
                                    violation_error_message="There is already a city with this name."),
        ]

    def __str__(self):
        return self.name

    @property
    def label(self):
        """How a chosen city is shown: "Rawalpindi · Potohar Plateau"."""
        return f"{self.name} · {self.region.name}"


# Soils and ecological roles a seller can pick on Add a plant (several of each).
# They are stored as comma-separated text in suitable_soils / ecological_role,
# which matching/vocabulary.py already reads by keyword.
SOIL_CHOICES = [
    ("Sandy", "Drains fast"),
    ("Loam", "Balanced, rich"),
    ("Clay", "Holds water"),
    ("Rocky", "Stony, well drained"),
]
ECOLOGICAL_ROLE_CHOICES = [
    "Shade & cooling",
    "Food",
    "Pollinators",
    "Erosion control",
    "Ornamental",
    "Medicinal",
]


class PlantSpeciesQuerySet(models.QuerySet):
    def not_removed(self):
        """Every listing its seller hasn't removed (US-14)."""
        return self.filter(is_removed=False)


class PlantSpecies(models.Model):
    """A species offered for sale by a seller (ERD: "PlantSpecies (Listing)")."""

    class Setting(models.TextChoices):
        INDOOR = "INDOOR", "Indoor"
        OUTDOOR = "OUTDOOR", "Outdoor"
        BOTH = "BOTH", "Both"

    class LightNeed(models.TextChoices):
        FULL_SUN = "Full sun", "Full sun"
        PARTIAL_SHADE = "Partial shade", "Partial shade"
        SHADE = "Shade", "Shade"

    class WaterNeed(models.TextChoices):
        LOW = "Low", "Low"
        MEDIUM = "Medium", "Medium"
        HIGH = "High", "High"

    # PROTECT: a seller who still has listings cannot be hard-deleted (their
    # listings may be referenced by past orders); deactivate the user instead.
    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="listings",
    )
    common_name = models.CharField(max_length=150)
    scientific_name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    light_need = models.CharField(max_length=50, choices=LightNeed.choices)
    water_need = models.CharField(max_length=50, choices=WaterNeed.choices)
    suitable_soils = models.CharField(max_length=255)
    setting = models.CharField(max_length=10, choices=Setting.choices)
    ecological_role = models.CharField(max_length=255, blank=True)
    is_invasive = models.BooleanField(default=False)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    # PositiveIntegerField adds CHECK ("stock_qty" >= 0) in the database, so
    # stock can never go below zero (proposal NFR "Data Integrity").
    stock_qty = models.PositiveIntegerField(default=0)
    image = models.ImageField(upload_to="species/", blank=True)
    is_active = models.BooleanField(default=True)
    # US-14 soft delete: a removed listing is hidden everywhere (catalogue,
    # matches, the seller's pages) but the row stays, so past orders that point
    # to it keep working. The seller can undo it straight afterwards (restore).
    is_removed = models.BooleanField(default=False)
    # Low stock alerts: True once the seller has been told this plant is low,
    # so they are not told again until it is restocked (notifications/low_stock.py).
    low_stock_alerted = models.BooleanField(default=False)
    removed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    regions = models.ManyToManyField(
        Region,
        through="SpeciesRegion",
        related_name="species",
        blank=True,
    )

    objects = PlantSpeciesQuerySet.as_manager()

    class Meta:
        verbose_name = "plant species"
        verbose_name_plural = "plant species"
        ordering = ["common_name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(setting__in=["INDOOR", "OUTDOOR", "BOTH"]),
                name="catalog_plantspecies_setting_valid",
            ),
            models.CheckConstraint(
                # US-13: a listing's price must be more than Rs 0.
                condition=models.Q(price__gt=0),
                name="catalog_plantspecies_price_gt_0",
            ),
        ]

    def __str__(self):
        return f"{self.common_name} ({self.scientific_name})"

    @property
    def has_photo(self):
        """True only if a photo was uploaded and its file is still there."""
        return bool(self.image) and self.image.storage.exists(self.image.name)

    @property
    def photo_url(self):
        """The plant's photo, or the leaf placeholder. Use this on every page."""
        return self.image.url if self.has_photo else static("catalog/img/placeholder.svg")

    def remove(self):
        """US-14: soft-delete this listing and take it out of every cart."""
        self.is_removed = True
        self.removed_at = timezone.now()
        self.save(update_fields=["is_removed", "removed_at", "updated_at"])
        self.cart_items.all().delete()

    def restore(self):
        """Undo remove(). For sale stays as it was; buyers' carts are not refilled."""
        self.is_removed = False
        self.removed_at = None
        self.save(update_fields=["is_removed", "removed_at", "updated_at"])

    @staticmethod
    def _split(text):
        return [part.strip() for part in (text or "").split(",") if part.strip()]

    @property
    def soil_list(self):
        return self._split(self.suitable_soils)

    @property
    def ecological_role_list(self):
        return self._split(self.ecological_role)


class SpeciesRegion(models.Model):
    """Junction table: which regions a species is native to."""

    # CASCADE: a link row has no meaning once its plant is gone.
    species = models.ForeignKey(PlantSpecies, on_delete=models.CASCADE, related_name="species_regions")
    # PROTECT (US-17): a region that any plant is native to cannot be deleted,
    # including a removed (soft-deleted) plant, whose row is kept.
    region = models.ForeignKey(Region, on_delete=models.PROTECT, related_name="species_regions")

    class Meta:
        verbose_name = "species region"
        constraints = [
            models.UniqueConstraint(fields=["species", "region"], name="catalog_speciesregion_unique_pair"),
        ]

    def __str__(self):
        return f"{self.species.common_name} in {self.region.name}"


def cities_by_province():
    """[(province label, [cities...]), ...] for the "Your city" drop-down (optgroups)."""
    groups = {}
    for city in City.objects.select_related("region").order_by("name"):
        groups.setdefault(city.get_province_display(), []).append(city)
    return sorted(groups.items())
