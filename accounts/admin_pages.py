"""The admin workspace pages: Users, Reports and Settings.

They are for reading. Changes are made in the Django admin site, which keeps its
own permission checks, so each page links there.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import TruncMonth
from django.shortcuts import render

from catalog.models import PlantSpecies, Region
from orders.models import Order, OrderItem

from .models import User
from .ui import page_band

USERS_PER_PAGE = 20


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(request, *args, **kwargs):
        if request.user.role != User.Role.ADMIN:
            raise PermissionDenied("Only admins can open this page.")
        return view(request, *args, **kwargs)
    return wrapped


@admin_required
def users(request):
    term = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    found = User.objects.order_by("-date_joined", "-pk")
    if term:
        found = found.filter(Q(full_name__icontains=term) | Q(email__icontains=term))
    if role in User.Role.values:
        found = found.filter(role=role)
    else:
        role = ""
    context = {
        "page": Paginator(found, USERS_PER_PAGE).get_page(request.GET.get("page")),
        "term": term,
        "role": role,
        "roles": User.Role.choices,
        **page_band(request, "Users", "Everyone with a Basera account.", ("Users", None)),
    }
    return render(request, "accounts/admin_users.html", context)


@admin_required
def reports(request):
    """Cancelled orders are counted by status but left out of every sales figure."""
    value = ExpressionWrapper(F("unit_price") * F("quantity"),
                              output_field=DecimalField(max_digits=12, decimal_places=2))
    counted = Order.objects.exclude(status=Order.Status.CANCELLED)
    lines = OrderItem.objects.exclude(order__status=Order.Status.CANCELLED)
    by_status = dict(Order.objects.values_list("status").annotate(n=Count("pk")).order_by())

    context = {
        "statuses": [(label, by_status.get(key, 0)) for key, label in Order.Status.choices],
        "months": (counted.annotate(month=TruncMonth("placed_at")).values("month")
                   .annotate(orders=Count("pk"), total=Sum("total_amount")).order_by("-month")),
        "plants": (lines.values("species_id", "species__common_name")
                   .annotate(units=Sum("quantity"), total=Sum(value))
                   .order_by("-units", "species__common_name")[:10]),
        "sellers": (lines.values("species__seller_id", "species__seller__full_name")
                    .annotate(units=Sum("quantity"), total=Sum(value))
                    .order_by("-total", "species__seller__full_name")),
        **page_band(request, "Reports", "Orders and sales across Basera.", ("Reports", None)),
    }
    return render(request, "accounts/admin_reports.html", context)


@admin_required
def settings_page(request):
    context = {
        "region_count": Region.objects.count(),
        "listing_count": PlantSpecies.objects.not_removed().count(),
        "user_count": User.objects.count(),
        **page_band(request, "Settings", "Your account and the platform's reference data.", ("Settings", None)),
    }
    return render(request, "accounts/admin_settings.html", context)
