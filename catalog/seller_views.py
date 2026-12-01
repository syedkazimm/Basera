"""Seller pages for plant listings.

US-13 Create a species listing: Add a plant.
US-14 Edit or remove a listing: Edit a plant, Remove a plant (with confirmation).
US-16 My listings dashboard: My plants, with search and an Active / Inactive filter.
"""

import os

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from accounts.ui import page_band

from .forms import MAX_IMAGE_BYTES, ListingForm
from .models import SOIL_CHOICES, PlantSpecies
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
    if not listing or not listing.image:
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
        messages.success(request, f"{listing.common_name} was removed. Past orders still show it.")
        return redirect("seller_listings")
    return render(request, "catalog/remove_listing.html", {
        "listing": listing,
        **page_band(request, f"Remove {listing.common_name}", "Buyers will no longer see it.",
                    (listing.common_name, reverse("species_detail", args=[listing.pk])), ("Remove", None)),
    })


# US-16: the filter pills on My plants. Inactive means the seller has paused
# it (For sale off); removed plants are never listed.
STATUS_FILTERS = {
    "all": ("All", {}),
    "active": ("Active", {"is_active": True}),
    "inactive": ("Inactive", {"is_active": False}),
}


@login_required
def my_listings(request):
    """US-16: only the seller's own plants, with price, stock and status.

    Search by name (case-insensitive, common or scientific) and filter
    All / Active / Inactive. Typing in the search box swaps in just the
    results with HTMX; without JavaScript the form still works.
    """
    _seller_required(request)
    term = request.GET.get("q", "").strip()
    status = request.GET.get("status", "all")
    if status not in STATUS_FILTERS:
        status = "all"

    mine = PlantSpecies.objects.not_removed().filter(seller=request.user)
    matching = search_species(mine, term)
    filters = [
        {"key": key, "label": label, "count": matching.filter(**lookup).count(), "current": key == status}
        for key, (label, lookup) in STATUS_FILTERS.items()
    ]
    listings = matching.filter(**STATUS_FILTERS[status][1]).order_by("common_name")

    context = {
        "listings": listings,
        "term": term,
        "status": status,
        "filters": filters,
        "total": mine.count(),
        **page_band(request, "My plants", "Everything you sell, in one place.", ("My plants", None)),
    }
    template = "catalog/_my_listings_results.html" if request.headers.get("HX-Request") else "catalog/my_listings.html"
    return render(request, template, context)
