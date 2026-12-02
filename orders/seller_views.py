"""US-25: a seller sees the orders that contain their plants and moves each one
along Pending, Confirmed, Shipped, Delivered. Cancelled orders cannot move."""

from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.http import require_POST

from accounts.ui import page_band

from .models import Order, OrderItem

STATUS_FILTERS = [("all", "All")] + [(value, label) for value, label in Order.Status.choices]


def _seller_required(request):
    if not request.user.is_seller:
        raise PermissionDenied("Only sellers can manage orders.")


def _orders_url(status):
    url = reverse("seller_orders")
    return f"{url}?{urlencode({'status': status})}" if status and status != "all" else url


@login_required
def seller_orders(request):
    _seller_required(request)
    status = request.GET.get("status", "all")
    if status not in dict(STATUS_FILTERS):
        status = "all"

    mine = OrderItem.objects.filter(species__seller=request.user)
    base = Order.objects.filter(items__species__seller=request.user).distinct()
    counts = {key: (base if key == "all" else base.filter(status=key)).count() for key, _ in STATUS_FILTERS}
    orders = list(
        (base if status == "all" else base.filter(status=status))
        .select_related("user")
        .order_by("-placed_at", "-pk")
    )

    items_by_order = {}
    for item in mine.filter(order__in=orders).select_related("species"):
        items_by_order.setdefault(item.order_id, []).append(item)
    for order in orders:
        order.my_items = items_by_order.get(order.pk, [])
        order.my_total = sum((item.total for item in order.my_items), Decimal("0"))
        order.next_label = Order.Status(order.next_status).label if order.next_status else ""

    context = {
        "orders": orders,
        "status": status,
        "filters": [
            {"key": key, "label": label, "count": counts[key], "current": key == status}
            for key, label in STATUS_FILTERS
        ],
        **page_band(request, "Orders", "Orders that include your plants.", ("Orders", None)),
    }
    return render(request, "orders/seller_orders.html", context)


@login_required
@require_POST
def advance_order(request, pk):
    _seller_required(request)
    back = _orders_url(request.POST.get("status", "all"))

    if not OrderItem.objects.filter(order_id=pk, species__seller=request.user).exists():
        raise Http404("No such order.")

    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=pk)
        seen = request.POST.get("from_status", "")
        if seen and seen != order.status:
            messages.info(
                request,
                f"Order {order.number} is already {order.get_status_display().lower()}. Nothing was changed.",
            )
            return redirect(back)
        target = order.next_status
        if target is None:
            messages.error(
                request,
                f"Order {order.number} is {order.get_status_display().lower()} and cannot move any further.",
            )
            return redirect(back)
        order.status = target
        order.save(update_fields=["status"])

    messages.success(request, f"Order {order.number} is now {order.get_status_display().lower()}.")
    return redirect(back)
