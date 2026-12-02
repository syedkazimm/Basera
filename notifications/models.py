"""Low stock notifications for sellers.

NotificationSettings: each seller's choices (alerts on/off, email and/or the
in-app bell, and the low-stock level, 5 unless they change it).
Notification: one in-app alert, shown under the bell in the seller header.

The "already alerted" flag that stops repeat alerts lives on the listing
(catalog.PlantSpecies.low_stock_alerted); see notifications/low_stock.py.
"""

from django.conf import settings
from django.db import models

DEFAULT_THRESHOLD = 5
MIN_THRESHOLD = 1
MAX_THRESHOLD = 50


class NotificationSettings(models.Model):
    # CASCADE: the settings belong to the seller.
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_settings",
    )
    low_stock_enabled = models.BooleanField(default=True)
    by_email = models.BooleanField(default=True)
    in_app = models.BooleanField(default=True)
    # Alert when a plant's stock drops below this number.
    low_stock_threshold = models.PositiveSmallIntegerField(default=DEFAULT_THRESHOLD)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "notification settings"
        verbose_name_plural = "notification settings"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(low_stock_threshold__gte=MIN_THRESHOLD, low_stock_threshold__lte=MAX_THRESHOLD),
                name="notifications_settings_threshold_1_to_50",
            ),
        ]

    def __str__(self):
        return f"Notification settings for {self.user}"

    @classmethod
    def for_user(cls, user):
        """The seller's settings; the defaults until they save their own."""
        found = cls.objects.filter(user=user).first()
        return found or cls(user=user)


class Notification(models.Model):
    class Kind(models.TextChoices):
        LOW_STOCK = "LOW_STOCK", "Low stock"

    # CASCADE: notifications belong to the user who receives them.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.LOW_STOCK)
    # SET_NULL keeps the notification if the listing row ever goes; the name is copied below.
    species = models.ForeignKey(
        "catalog.PlantSpecies", on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications",
    )
    species_name = models.CharField(max_length=150)
    stock_qty = models.PositiveIntegerField()
    threshold = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["user", "read_at"], name="notif_user_read_idx")]

    def __str__(self):
        return f"{self.get_kind_display()}: {self.species_name} ({self.stock_qty} left) for {self.user}"

    @property
    def is_unread(self):
        return self.read_at is None

    @property
    def title(self):
        return f"{self.species_name} is running low"

    @property
    def age(self):
        """"Just now" for the first minute, then Django's "5 minutes ago" style."""
        from django.utils import timezone
        from django.utils.timesince import timesince

        if (timezone.now() - self.created_at).total_seconds() < 60:
            return "Just now"
        return f"{timesince(self.created_at).split(',')[0]} ago"
