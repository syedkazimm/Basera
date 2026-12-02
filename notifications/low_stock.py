"""Low stock alerts for sellers.

Call check_low_stock(listing ids) after anything changes a listing's stock
(an order, the seller's - / + buttons, the edit form). For each listing:

* stock below the seller's level and not yet alerted -> alert once and remember
  it (PlantSpecies.low_stock_alerted = True);
* still below and already alerted -> nothing (no duplicate alerts);
* back at or above the level -> forget it, so the next drop alerts again (re-arm).

Each listing has its own flag, so plants alert independently. The seller's
NotificationSettings decide whether anything is sent and how (email, the bell,
or both). Removed listings and paused ones (For sale off) never alert.

The flag is set with a conditional UPDATE, so two orders finishing at the same
moment can't both send an alert for the same drop.
"""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.http import urlencode

from catalog.models import PlantSpecies

from .models import Notification, NotificationSettings


def _site_url(request=None):
    if request is not None:
        return request.build_absolute_uri("/").rstrip("/")
    return settings.SITE_URL


def check_low_stock(listing_ids, request=None):
    """Alert, stay quiet or re-arm for each listing; returns the listings that alerted."""
    alerted = []
    listings = (
        PlantSpecies.objects.filter(pk__in=list(listing_ids), is_removed=False)
        .select_related("seller")
        .order_by("pk")
    )
    prefs_by_seller = {}
    for listing in listings:
        prefs = prefs_by_seller.get(listing.seller_id)
        if prefs is None:
            prefs = prefs_by_seller[listing.seller_id] = NotificationSettings.for_user(listing.seller)
        level = prefs.low_stock_threshold

        if listing.stock_qty >= level:
            # Restocked: re-arm so the next drop sends a new alert.
            PlantSpecies.objects.filter(pk=listing.pk, low_stock_alerted=True).update(low_stock_alerted=False)
            continue
        if not listing.is_active:
            continue  # paused plants aren't for sale, so they don't need restocking alerts
        # Below the level: only the first check after a drop gets to flip the flag.
        if not PlantSpecies.objects.filter(pk=listing.pk, low_stock_alerted=False).update(low_stock_alerted=True):
            continue
        if not prefs.low_stock_enabled or not (prefs.by_email or prefs.in_app):
            continue  # the seller turned alerts off
        _send(listing, prefs, level, request)
        alerted.append(listing)
    return alerted


def restock_url(listing):
    """Where the alert's "Restock" link goes: this plant in My plants."""
    return f"{reverse('seller_listings')}?{urlencode({'q': listing.common_name})}"


def _send(listing, prefs, level, request):
    if prefs.in_app:
        Notification.objects.create(
            user=listing.seller,
            kind=Notification.Kind.LOW_STOCK,
            species=listing,
            species_name=listing.common_name,
            stock_qty=listing.stock_qty,
            threshold=level,
        )
    if prefs.by_email and listing.seller.email:
        site = _site_url(request)
        context = {
            "seller": listing.seller,
            "listing": listing,
            "level": level,
            "restock_link": site + restock_url(listing),
            "settings_link": site + reverse("notification_settings"),
            "photo_link": site + listing.image.url if listing.has_photo else "",
        }
        subject = render_to_string("notifications/emails/low_stock_subject.txt", context).strip()
        text = render_to_string("notifications/emails/low_stock.txt", context)
        html = render_to_string("notifications/emails/low_stock.html", context)
        message = EmailMultiAlternatives(subject, text, settings.DEFAULT_FROM_EMAIL, [listing.seller.email])
        message.attach_alternative(html, "text/html")
        # Only send once the stock change is really saved.
        transaction.on_commit(lambda: message.send(fail_silently=True))
