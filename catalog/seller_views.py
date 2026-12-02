"""Seller pages for plant listings.

US-13 Create a species listing: Add a plant.
US-14 Edit or remove a listing: Edit a plant, Remove a plant (with confirmation).
US-16 My listings dashboard: My plants, with search and an Active / Inactive filter.
US-15 Manage stock and availability: the - / + stock buttons and the For sale switch.
"""

import os

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.http import require_POST

from accounts.ui import page_band
from notifications.low_stock import check_low_stock
from notifications.models import NotificationSettings

from .forms import MAX_IMAGE_BYTES, ListingForm
from .models import SOIL_CHOICES, PlantSpecies, Region
from .queries import search_species

# Short hints and icons on the choice cards (wireframe "Add a plant").
CARD_DETAILS = {
    "light_need": {
        "Full sun": ("6+ hours of direct sun", "sun"),
        "Partial shade": ("3–6 hours of sun", "cloud"),
        "Shade": ("Under 3 hours of sun", "moon"),
    },
    "water_need": {
        "Low": ("Once a week or less", "drop"),
        "Medium": ("A few times a week", "drop"),
        "High": ("Daily or irrigated", "drop"),
    },
    "setting": {
        "INDOOR": ("Inside a room or balcony", "home"),
        "OUTDOOR": ("Garden, yard or rooftop", "sun"),
        "BOTH": ("Happy in either", "both"),
    },
    "soils": {name: (hint, "layers") for name, hint in SOIL_CHOICES},
}
CHOICE_GROUPS = ("regions", "light_need", "water_need", "soils", "setting", "ecological_roles")


def _options(bound_field):
    """The choices of a form field, with whether each one is currently chosen."""
    value = bound_field.value()
    if value is None:
        chosen = set()
    elif isinstance(value, (list, tuple)):
        chosen = {str(getattr(v, "pk", v)) for v in value}
    else:
        chosen = {str(value)}
    details = CARD_DETAILS.get(bound_field.name, {})
    if bound_field.name == "regions":
        # Each zone with a few cities people know, e.g. "Lahore, Faisalabad, Multan".
        details = {str(r.pk): (r.example_cities(), "pin") for r in Region.objects.prefetch_related("cities")}
    options = []
    for index, (key, label) in enumerate(bound_field.field.choices):
        key = str(getattr(key, "value", key))
        if not key:
            continue
        hint, icon = details.get(key, ("", ""))
        options.append({
            "id": f"id_{bound_field.name}_{index}",
            "value": key, "label": label, "hint": hint, "icon": icon,
            "checked": key in chosen,
        })
    return options


def _current_photo(listing):
    """Name, size and URL of a listing's saved photo, or None."""
    if not listing or not listing.has_photo:
        return None
    try:
        size = listing.image.size
    except OSError:  # the file is missing from media/
        return None
    return {"url": listing.image.url, "name": os.path.basename(listing.image.name), "size": size}


def _form_page(request, form, listing=None):
    rejected_file = request.FILES.get("image") if form.errors.get("image") else None
    if listing:
        band = page_band(request, f"Edit {listing.common_name}",
                         "Changes show in the catalogue and in matches as soon as you save.",
                         (listing.common_name, reverse("species_detail", args=[listing.pk])), ("Edit", None))
    else:
        band = page_band(request, "Add a plant", "List a native plant so buyers can find it.", ("Add a plant", None))
    return render(request, "catalog/listing_form.html", {
        "form": form,
        "listing": listing,
        "groups": {name: _options(form[name]) for name in CHOICE_GROUPS},
        "current_photo": _current_photo(listing),
        "rejected_file": rejected_file,
        "max_image_bytes": MAX_IMAGE_BYTES,
        **band,
    })


def _seller_required(request):
    if not request.user.is_seller:
        raise PermissionDenied("Only sellers can add or change plants.")


def _own_listing(request, pk):
    """The seller's own listing, for editing or removing (US-14).

    Removed listings are gone (404). Another seller's listing is a 403, and
    nothing is changed.
    """
    _seller_required(request)
    listing = get_object_or_404(PlantSpecies.objects.not_removed(), pk=pk)
    if listing.seller_id != request.user.pk:
        raise PermissionDenied("This plant belongs to another seller.")
    return listing


@login_required
def add_listing(request):
    """US-13: a seller lists a native plant. It is in the catalogue straight away."""
    _seller_required(request)
    if request.method == "POST":
        form = ListingForm(request.POST, request.FILES)
        if form.is_valid():
            form.instance.seller = request.user
            with transaction.atomic():
                listing = form.save()
            check_low_stock([listing.pk], request=request)
            messages.success(request, f"{listing.common_name} is published. Buyers can find it in the catalogue now.")
            return redirect("species_detail", pk=listing.pk)
    else:
        form = ListingForm()
    return _form_page(request, form)


@login_required
def edit_listing(request, pk):
    """US-14: the owner edits a listing. Buyers see the changes as soon as it's saved."""
    listing = _own_listing(request, pk)
    if request.method == "POST":
        form = ListingForm(request.POST, request.FILES, instance=listing)
        if form.is_valid():
            with transaction.atomic():
                listing = form.save()
            check_low_stock([listing.pk], request=request)
            messages.success(request, "Changes saved. Buyers see them in the catalogue and their matches now.")
            return redirect("species_detail", pk=listing.pk)
        # Keep the saved name in the title and preview, not a half-typed one.
        listing.refresh_from_db()
    else:
        form = ListingForm(instance=listing)
    return _form_page(request, form, listing)


@login_required
def remove_listing(request, pk):
    """US-14: asks first (GET), then soft-deletes the listing (POST)."""
    listing = _own_listing(request, pk)
    if request.method == "POST":
        listing.remove()
        messages.success(request, f"{listing.common_name} was removed. Past orders still show it.",
                         extra_tags=f"undo {reverse('listing_restore', args=[listing.pk])}")
        return redirect("seller_listings")
    return render(request, "catalog/remove_listing.html", {
        "listing": listing,
        **page_band(request, f"Remove {listing.common_name}", "Buyers will no longer see it.",
                    (listing.common_name, reverse("species_detail", args=[listing.pk])), ("Remove", None)),
    })


@require_POST
@login_required
def restore_listing(request, pk):
    """The Undo button after removing a plant. Owner only."""
    _seller_required(request)
    listing = get_object_or_404(PlantSpecies, pk=pk)
    if listing.seller_id != request.user.pk:
        raise PermissionDenied("This plant belongs to another seller.")
    if listing.is_removed:
        listing.restore()
        check_low_stock([listing.pk], request=request)
        state = "back on sale" if listing.is_active else "back in My plants (still not for sale)"
        messages.success(request, f"{listing.common_name} is {state}.")
    return redirect("seller_listings")


# US-16: the filter pills on My plants. Inactive means the seller has paused
# it (For sale off); removed plants are never listed.
STATUS_FILTERS = {
    "all": ("All", {}),
    "active": ("Active", {"is_active": True}),
    "inactive": ("Inactive", {"is_active": False}),
}


def _read_list_state(data):
    """The search term and filter of the My plants page (from GET, or hidden fields in a POST)."""
    term = data.get("q", "").strip()
    status = data.get("status", "all")
    return term, (status if status in STATUS_FILTERS else "all")


def _listings_context(request, term, status):
    mine = PlantSpecies.objects.not_removed().filter(seller=request.user)
    matching = search_species(mine, term)
    filters = [
        {"key": key, "label": label, "count": matching.filter(**lookup).count(), "current": key == status}
        for key, (label, lookup) in STATUS_FILTERS.items()
    ]
    level = NotificationSettings.for_user(request.user).low_stock_threshold
    # US-15 / low stock: active plants with a little stock left (0 shows as Out of stock).
    running_low = list(
        mine.filter(is_active=True, stock_qty__gt=0, stock_qty__lt=level).order_by("stock_qty", "common_name")
    )
    return {
        "listings": matching.filter(**STATUS_FILTERS[status][1]).order_by("common_name"),
        "term": term,
        "status": status,
        "filters": filters,
        "total": mine.count(),
        "low_level": level,
        "running_low": running_low,
        **page_band(request, "My plants", "Everything you sell, in one place.", ("My plants", None)),
    }


def _render_listings(request, term, status):
    """The full page, or just the results block when HTMX asks for it."""
    template = "catalog/_my_listings_results.html" if request.headers.get("HX-Request") else "catalog/my_listings.html"
    return render(request, template, _listings_context(request, term, status))


@login_required
def my_listings(request):
    """US-16: only the seller's own plants, with price, stock and status.

    Search by name (case-insensitive, common or scientific) and filter
    All / Active / Inactive. Typing in the search box swaps in just the
    results with HTMX; without JavaScript the form still works.
    """
    _seller_required(request)
    term, status = _read_list_state(request.GET)
    return _render_listings(request, term, status)


def _back_to_list(request, term, status):
    """After a - / + or For sale change: the refreshed table (HTMX) or the page again."""
    if request.headers.get("HX-Request"):
        return _render_listings(request, term, status)
    query = urlencode({k: v for k, v in (("q", term), ("status", status)) if v and v != "all"})
    return redirect(reverse("seller_listings") + (f"?{query}" if query else ""))


@require_POST
@login_required
def change_stock(request, pk):
    """US-15: the - / + buttons on My plants. Stock never goes below 0.

    The change happens in the database (F expressions), so it can't undo an
    order placed at the same moment. Then the low stock alert check runs.
    """
    listing = _own_listing(request, pk)
    step = request.POST.get("step")
    rows = PlantSpecies.objects.filter(pk=listing.pk)
    if step == "up":
        rows.update(stock_qty=F("stock_qty") + 1)
    elif step == "down":
        rows.filter(stock_qty__gt=0).update(stock_qty=F("stock_qty") - 1)
    check_low_stock([listing.pk], request=request)
    return _back_to_list(request, *_read_list_state(request.POST))


@require_POST
@login_required
def set_for_sale(request, pk):
    """US-15: the For sale switch. Off hides the plant from buyers without removing it."""
    listing = _own_listing(request, pk)
    on = request.POST.get("for_sale") == "on"
    PlantSpecies.objects.filter(pk=listing.pk).update(is_active=on)
    if on:
        check_low_stock([listing.pk], request=request)
    else:
        # A paused plant can't be bought, so take it out of buyers' carts.
        listing.cart_items.all().delete()
    if not request.headers.get("HX-Request"):
        messages.success(request, f"{listing.common_name} is {'for sale again' if on else 'hidden from buyers'}.")
    return _back_to_list(request, *_read_list_state(request.POST))
