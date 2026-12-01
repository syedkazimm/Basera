from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.ui import page_band
from catalog.models import PlantSpecies

from .forms import NotificationSettingsForm
from .low_stock import restock_url
from .models import Notification, NotificationSettings


def _seller_required(request):
    if not request.user.is_seller:
        raise PermissionDenied("Only sellers have notification settings.")


@login_required
def notification_settings(request):
    """Low stock alerts: on/off, email and/or in-app, and the low-stock level."""
    _seller_required(request)
    current = NotificationSettings.for_user(request.user)
    if request.method == "POST":
        form = NotificationSettingsForm(request.POST, instance=current)
        if form.is_valid():
            prefs = form.save()
            # A higher level can't send alerts by itself, but a lower one re-arms
            # plants that are now at or above it, so their next drop alerts again.
            PlantSpecies.objects.filter(
                seller=request.user, low_stock_alerted=True, stock_qty__gte=prefs.low_stock_threshold,
            ).update(low_stock_alerted=False)
            messages.success(request, "Notification settings saved.")
            return redirect("notification_settings")
    else:
        form = NotificationSettingsForm(instance=current)
    return render(request, "notifications/settings.html", {
        "form": form,
        **page_band(request, "Notifications", "Choose what we tell you about, and how.",
                    ("My plants", reverse("seller_listings")), ("Notifications", None)),
    })


@login_required
def open_notification(request, pk):
    """Marks one alert as read and opens its plant in My plants."""
    note = get_object_or_404(Notification, pk=pk, user=request.user)
    if note.read_at is None:
        note.read_at = timezone.now()
        note.save(update_fields=["read_at"])
    if note.species and not note.species.is_removed:
        return redirect(restock_url(note.species))
    return redirect("seller_listings")


@require_POST
@login_required
def mark_all_read(request):
    Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
    back = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        back = reverse("seller_listings")
    return redirect(back)
