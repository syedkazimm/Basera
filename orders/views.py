"""The cart (US-19) and checkout (US-21): add a plant, change how many, take
it out again, then turn the cart into a real Cash-on-Delivery order.

One CartItem row per species — the model enforces UNIQUE(user, species) — so
adding a plant that is already in the cart raises its quantity instead of
creating a second line. Stock is the ceiling everywhere: a line never holds
more plants than the listing has, and invasive or out-of-stock listings never
enter the cart at all.

Every change is a POST. Without JavaScript it stores a Django message and
redirects back; the HTMX version answers with a fragment that swaps the cart
body in place, and reports what happened through an HX-Trigger event that the
page turns into a toast, so nothing reloads either way.
"""

import json
from decimal import Decimal
from functools import wraps

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F, Prefetch, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.http import require_POST

from accounts.ui import page_band
from catalog.models import PlantSpecies
from catalog.queries import visible_species
from growprofiles.models import GrowProfile
from notifications.low_stock import check_low_stock

from .forms import CheckoutForm, RegionForm
from .models import CartItem, Order, OrderItem


ORDER_PROFILE_KEY = "order_grow_profile"


def _is_htmx(request):
    """True for the in-place requests the cart buttons send."""
    return request.headers.get("HX-Request") == "true"


def _notify(request, level, text):
    """Queue one line of feedback for whichever way this request is answered."""
    if _is_htmx(request):
        notices = getattr(request, "_cart_notices", [])
        notices.append({"message": text, "level": level})
        request._cart_notices = notices
    else:
        getattr(messages, level)(request, text)


def _back(request, fallback):
    """Return to the page the form came from, if it is on this site."""
    target = request.POST.get("next") or ""
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return fallback


def _refuse_non_customers(request):
    """Only customers shop here: sellers and admins own or run the shop."""
    if request.user.is_customer:
        return None
    _notify(request, "error", "Only customer accounts can shop on Basera.")
    if _is_htmx(request):
        return _finish(request, None, fragment="orders/_cart_toast.html")
    return redirect("home")


def requires_customer(view):
    """login_required + customer-only, in a shape HTMX understands.

    A plain redirect would make HTMX swap the login page into the cart, so an
    expired session answers with HX-Redirect instead and the browser navigates.
    """

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            if _is_htmx(request):
                response = HttpResponse(status=204)
                response["HX-Redirect"] = f"{reverse('login')}?next={request.get_full_path()}"
                return response
            return redirect_to_login(request.get_full_path())
        refused = _refuse_non_customers(request)
        if refused is not None:
            return refused
        return view(request, *args, **kwargs)

    return wrapper


def _cart_lines(user):
    """The cart as the templates want it: one dict per line, plus the totals."""
    items = (
        CartItem.objects.filter(user=user)
        .select_related("species", "species__seller")
        .order_by("added_at")
    )
    lines, subtotal = [], Decimal("0.00")
    for item in items:
        species = item.species
        line_total = species.price * item.quantity
        subtotal += line_total
        lines.append(
            {
                "species": species,
                "quantity": item.quantity,
                "line_total": line_total,
                # A listing can sell out or be withdrawn while it sits in a cart.
                "unavailable": species.stock_qty < 1 or species.is_invasive or not species.is_active,
                "at_limit": item.quantity >= species.stock_qty,
            }
        )
    return lines, subtotal, sum(line["quantity"] for line in lines)


def _finish(request, back, *, fragment="orders/_cart_response.html", extra=None):
    """Answer the request: a fragment in place for HTMX, a redirect otherwise."""
    if not _is_htmx(request):
        return redirect(back)

    if fragment == "orders/_cart_response.html":
        lines, subtotal, plant_count = _cart_lines(request.user)
        context = {
            "lines": lines,
            "subtotal": subtotal,
            "plant_count": plant_count,
            "any_unavailable": any(line["unavailable"] for line in lines),
        }
    else:
        context = {}
    context.update(extra or {})
    response = render(request, fragment, context)

    notices = getattr(request, "_cart_notices", None)
    if notices:
        # htmx turns this into an event the page listens for (see botanical.js).
        response["HX-Trigger"] = json.dumps({"cart:notice": notices[0]})
    return response


def _requested_quantity(request):
    """The quantity posted with an Add-to-cart form, 1 when missing or odd."""
    try:
        quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        return 1
    return max(1, quantity)


@requires_customer
def cart_view(request):
    """The cart page: every line, what it costs, and what is left in stock."""
    lines, subtotal, plant_count = _cart_lines(request.user)
    context = {
        "lines": lines,
        "subtotal": subtotal,
        "plant_count": plant_count,
        "any_unavailable": any(line["unavailable"] for line in lines),
        **page_band(
            request,
            "Your cart",
            "Plants waiting for your patch.",
            ("Catalogue", reverse("catalogue")),
            ("Cart", None),
        ),
    }
    return render(request, "orders/cart.html", context)


# Set once the region warning has been shown, so it is a single warning per log in.
REGION_WARNED = "region_warned"


def _go_to_checkout(request):
    """Send the whole browser to checkout, from a link, a form or HTMX."""
    if _is_htmx(request):
        response = HttpResponse(status=204)
        response["HX-Redirect"] = reverse("checkout")
        return response
    return redirect("checkout")


@requires_customer
def checkout_region(request):
    """The one-time warning between the cart and checkout for a customer with no region.

    It never blocks an order. GET shows it the first time and goes straight to
    checkout afterwards, however it was dismissed. POST saves the chosen region.
    With HTMX it is a dialog on the cart page; without JavaScript, its own page.
    """
    if request.method == "POST":
        form = RegionForm(request.POST)
        if form.is_valid():
            city = form.cleaned_data["city"]
            request.user.city = city
            request.user.region = city.region  # the zone behind the city
            request.user.save(update_fields=["city", "region"])
            return _go_to_checkout(request)
        template = "orders/_region_form.html" if _is_htmx(request) else "orders/region_warning.html"
    else:
        if (
            request.user.region_id
            or request.session.get(REGION_WARNED)
            or not CartItem.objects.filter(user=request.user).exists()
        ):
            return _go_to_checkout(request)
        request.session[REGION_WARNED] = True
        form = RegionForm()
        template = "orders/_region_dialog.html" if _is_htmx(request) else "orders/region_warning.html"

    context = {"form": form}
    if not _is_htmx(request):
        context.update(page_band(
            request,
            "Checkout",
            "One thing before you order.",
            ("Cart", reverse("cart")),
            ("Checkout", None),
        ))
    return render(request, template, context)


@requires_customer
def checkout(request):
    """US-21: turn the cart into a Cash-on-Delivery order.

    GET shows the delivery form prefilled from the user's profile. POST checks
    every line again (stock can have moved since the cart was last open) and
    creates the order in one transaction: item prices are snapshotted, the
    listings' stock is decremented with F() expressions so two buyers racing
    for the last plant cannot both win, and the cart is emptied.
    """
    lines, subtotal, plant_count = _cart_lines(request.user)

    sellable = [line for line in lines if not line["unavailable"]]
    if not sellable:
        # An empty cart — or one whose every line has sold out or been
        # withdrawn — has nothing to check out.
        _notify(request, "error", "Your cart has nothing available to check out.")
        return _finish(request, reverse("cart"))

    initial = {
        "delivery_name": request.user.full_name,
        "delivery_address": request.user.default_address,
        "city": request.user.default_city,
        "phone": request.user.phone,
    }
    form = CheckoutForm(initial=initial)

    if request.method == "POST":
        form = CheckoutForm(request.POST)
        if form.is_valid():
            profile = GrowProfile.objects.filter(
                pk=request.session.get(ORDER_PROFILE_KEY), user=request.user
            ).first()
            try:
                order = _place_order(request.user, form, profile)
                # Low stock alerts for the sellers whose stock just went down.
                check_low_stock(list(order.items.values_list("species_id", flat=True)), request=request)
            except ValidationError as error:
                # Something sold out between loading the page and placing the
                # order; send the buyer back to the cart to see the new state.
                _notify(request, "error", "; ".join(error.messages))
                return _finish(request, reverse("cart"))
            request.session.pop(ORDER_PROFILE_KEY, None)
            _send_confirmation(order)
            return redirect("order_summary", pk=order.pk)

    context = {
        "form": form,
        "lines": lines,
        "subtotal": subtotal,
        "plant_count": plant_count,
        "has_unavailable": len(sellable) < len(lines),
        **page_band(
            request,
            "Checkout",
            "Where should your plants go?",
            ("Catalogue", reverse("catalogue")),
            ("Cart", reverse("cart")),
            ("Checkout", None),
        ),
    }
    return render(request, "orders/checkout.html", context)


def _remember_grow_profile(request):
    raw = request.POST.get("grow_profile", "")
    if raw.isdigit() and GrowProfile.objects.filter(pk=int(raw), user=request.user).exists():
        request.session[ORDER_PROFILE_KEY] = int(raw)


def _send_confirmation(order):
    lines = "\n".join(
        f"- {item.species_name or item.species.common_name} x {item.quantity} at Rs {item.unit_price:,.0f}"
        for item in order.items.select_related("species")
    )
    body = (
        f"Hi {order.delivery_name},\n\n"
        f"Thank you for your order {order.number}.\n\n"
        f"{lines}\n\n"
        f"Total to pay on delivery: Rs {order.total_amount:,.0f} (Cash on Delivery)\n\n"
        f"Delivering to:\n{order.delivery_address}, {order.city}\n{order.phone}\n\n"
        "You can follow this order, or cancel it while it is still pending, under My orders.\n\n"
        "The Basera team"
    )
    send_mail(
        f"Your Basera order {order.number}",
        body,
        None,
        [order.user.email],
        fail_silently=True,
    )


def _place_order(user, form, grow_profile=None):
    """Create the Order and its items in one transaction, or raise ValidationError.

    The cart and every listing in it are read again here under row locks, so
    stock, availability and prices all come from the database at this moment,
    not from the page the buyer was looking at. Rows are locked in primary-key
    order so two checkouts that share plants cannot deadlock. If any line can
    no longer be sold, nothing is created and the cart is left as it was.
    """
    with transaction.atomic():
        cart = list(CartItem.objects.select_for_update().filter(user=user).order_by("species_id"))
        if not cart:
            raise ValidationError("Your cart is empty.")

        listings = {
            species.pk: species
            for species in PlantSpecies.objects.select_for_update()
            .filter(pk__in=[item.species_id for item in cart])
            .order_by("pk")
        }

        problems = []
        for item in cart:
            species = listings.get(item.species_id)
            if species is None or species.is_invasive or not species.is_active or species.is_removed:
                name = species.common_name if species else "A plant"
                problems.append(f"{name} is no longer available. Review your cart.")
            elif species.stock_qty < item.quantity:
                problems.append(
                    f"Only {species.stock_qty} of the {species.common_name} are left in stock."
                )
        if problems:
            raise ValidationError(problems)

        lines = [(listings[item.species_id], item.quantity) for item in cart]
        total = sum((species.price * quantity for species, quantity in lines), Decimal("0.00"))

        order = Order.objects.create(
            user=user,
            grow_profile=grow_profile,
            status=Order.Status.PENDING,
            delivery_name=form.cleaned_data["delivery_name"],
            delivery_address=form.cleaned_data["delivery_address"],
            city=form.cleaned_data["city"],
            phone=form.cleaned_data["phone"],
            payment_method=Order.PaymentMethod.COD,
            total_amount=total,
        )
        for species, quantity in lines:
            OrderItem.objects.create(
                order=order,
                species=species,
                quantity=quantity,
                unit_price=species.price,
            )
            # F() so the decrement happens in the database, not on a stale
            # Python copy of stock_qty.
            PlantSpecies.objects.filter(pk=species.pk).update(stock_qty=F("stock_qty") - quantity)

        CartItem.objects.filter(pk__in=[item.pk for item in cart]).delete()
        return order


@requires_customer
def order_summary(request, pk):
    """US-21: the confirmation page for one order — owner eyes only."""
    order = get_object_or_404(
        Order.objects.filter(user=request.user).prefetch_related(
            Prefetch("items", queryset=OrderItem.objects.select_related("species", "species__seller"))
        ),
        pk=pk,
    )
    context = {
        "order": order,
        "items": order.items.all(),
        "plant_count": sum(item.quantity for item in order.items.all()),
        **page_band(
            request,
            f"Order {order.number}",
            "Thank you — your plants are on their way.",
            ("My orders", reverse("my_orders")),
            (order.number, None),
        ),
    }
    return render(request, "orders/order_summary.html", context)


@requires_customer
def cancel_order(request, pk):
    """US-24: cancel a pending order and put its plants back in stock."""
    order = get_object_or_404(Order.objects.filter(user=request.user), pk=pk)

    if request.method == "POST":
        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order.pk)
            if not locked.can_cancel:
                messages.error(
                    request,
                    f"Order {locked.number} is {locked.get_status_display().lower()}, so it can no longer be cancelled.",
                )
                return redirect("order_summary", pk=order.pk)
            for item in locked.items.all():
                PlantSpecies.objects.filter(pk=item.species_id).update(
                    stock_qty=F("stock_qty") + item.quantity
                )
            locked.status = Order.Status.CANCELLED
            locked.save(update_fields=["status"])
        # Stock went back up, so re-arm the sellers' low stock alerts.
        check_low_stock([item.species_id for item in locked.items.all()], request=request)
        messages.success(request, f"Order {order.number} was cancelled and its plants went back into stock.")
        return redirect("order_summary", pk=order.pk)

    if not order.can_cancel:
        messages.error(
            request,
            f"Order {order.number} is {order.get_status_display().lower()}, so it can no longer be cancelled.",
        )
        return redirect("order_summary", pk=order.pk)

    context = {
        "order": order,
        "items": order.items.all(),
        **page_band(
            request,
            f"Cancel {order.number}",
            "Check the details before you cancel.",
            ("My orders", reverse("my_orders")),
            (order.number, reverse("order_summary", args=[order.pk])),
            ("Cancel", None),
        ),
    }
    return render(request, "orders/cancel_order.html", context)


@requires_customer
def my_orders(request):
    """US-23: the buyer's orders, newest first, with status, date and total."""
    orders = (
        Order.objects.filter(user=request.user)
        .annotate(plant_count=Sum("items__quantity"))
        .order_by("-placed_at", "-pk")
    )
    context = {
        "orders": orders,
        **page_band(
            request,
            "My orders",
            "Everything you have ordered on Basera.",
            ("Catalogue", reverse("catalogue")),
            ("My orders", None),
        ),
    }
    return render(request, "orders/my_orders.html", context)


@requires_customer
@require_POST
def add_to_cart(request, pk):
    """Add one plant (or raise its quantity) and go back where we came from."""
    species = get_object_or_404(visible_species(), pk=pk)
    back = _back(request, reverse("species_detail", args=[species.pk]))

    if species.is_invasive:
        _notify(request, "error", f"{species.common_name} is invasive, so Basera doesn't sell it.")
        return _finish(request, back, fragment="orders/_cart_toast.html")
    if species.stock_qty < 1:
        _notify(request, "error", f"{species.common_name} is out of stock right now.")
        return _finish(request, back, fragment="orders/_cart_toast.html")

    quantity = _requested_quantity(request)
    _remember_grow_profile(request)

    with transaction.atomic():
        clamped = quantity > species.stock_qty
        item, created = CartItem.objects.get_or_create(
            user=request.user,
            species=species,
            defaults={"quantity": min(quantity, species.stock_qty)},
        )
        if created:
            if clamped:
                _notify(
                    request,
                    "success",
                    f"{species.common_name}: {species.stock_qty} in your cart — that's all that's left in stock.",
                )
            else:
                _notify(request, "success", f"{species.common_name} is in your cart.")
        else:
            previous = item.quantity
            wanted = min(previous + quantity, species.stock_qty)
            if wanted <= previous:
                # Either the cart already holds every plant in stock, or the
                # listing was reduced after it went in: never quietly lower it.
                if previous > species.stock_qty:
                    _notify(
                        request,
                        "info",
                        f"Only {species.stock_qty} of the {species.common_name} are left in stock.",
                    )
                else:
                    _notify(
                        request,
                        "info",
                        f"All {species.stock_qty} of the {species.common_name} in stock are already in your cart.",
                    )
                return _finish(request, back, fragment="orders/_cart_toast.html")
            item.quantity = wanted
            item.save(update_fields=["quantity"])
            if previous + quantity > species.stock_qty:
                _notify(
                    request,
                    "success",
                    f"{species.common_name}: {wanted} in your cart — that's all that's left in stock.",
                )
            else:
                _notify(request, "success", f"{species.common_name}: {wanted} in your cart.")

    return _finish(request, back, fragment="orders/_cart_toast.html")


@requires_customer
@require_POST
def update_cart(request, pk):
    """Set a line's quantity, or move it by ±1 from the cart page stepper."""
    species = get_object_or_404(visible_species(), pk=pk)
    item = get_object_or_404(CartItem, user=request.user, species=species)
    back = _back(request, reverse("cart"))

    if species.stock_qty < 1:
        _notify(request, "error", f"{species.common_name} is out of stock, so it can't be increased.")
        return _finish(request, back)

    if "quantity" in request.POST:
        try:
            target = int(request.POST["quantity"])
        except (TypeError, ValueError):
            _notify(request, "error", "That quantity doesn't look right. Try again.")
            return _finish(request, back)
    else:
        try:
            delta = int(request.POST.get("delta", 0))
        except (TypeError, ValueError):
            delta = 0
        target = item.quantity + delta

    target = max(1, min(target, species.stock_qty))

    if target == item.quantity:
        if target == species.stock_qty:
            _notify(request, "info", f"There are only {species.stock_qty} of the {species.common_name} in stock.")
        return _finish(request, back)

    item.quantity = target
    item.save(update_fields=["quantity"])
    # The stepper already shows the new number, so only speak up elsewhere.
    if not _is_htmx(request):
        _notify(request, "success", f"{species.common_name}: {target} in your cart.")
    return _finish(request, back)


@requires_customer
@require_POST
def remove_from_cart(request, pk):
    """Take a plant out of the cart."""
    item = CartItem.objects.filter(user=request.user, species_id=pk).select_related("species").first()
    back = _back(request, reverse("cart"))

    if item is None:
        _notify(request, "info", "That plant wasn't in your cart.")
        return _finish(request, back)

    name = item.species.common_name
    undo_url = f"{reverse('cart_restore', args=[pk])}?{urlencode({'quantity': item.quantity})}"
    item.delete()
    text = f"{name} removed from your cart."
    if _is_htmx(request):
        # Shown inside the cart (not as a fading toast), so Undo stays reachable.
        return _finish(request, back, extra={"undo": {"message": text, "url": undo_url}})
    messages.success(request, text, extra_tags=f"undo {undo_url}")
    return _finish(request, back)


@requires_customer
@require_POST
def restore_to_cart(request, pk):
    """The Undo button after removing a line: the same quantity, if stock still allows."""
    species = visible_species().filter(pk=pk, is_invasive=False, stock_qty__gt=0).first()
    back = reverse("cart")
    if species is None:
        _notify(request, "error", "That plant is no longer available.")
        return _finish(request, back)

    try:
        wanted = max(1, int(request.GET.get("quantity", 1)))
    except ValueError:
        wanted = 1
    item = CartItem.objects.filter(user=request.user, species=species).first()
    if item is None:
        item = CartItem(user=request.user, species=species, quantity=0)
    # Pressing Undo twice, or after adding it again, never adds the plants twice.
    item.quantity = min(max(item.quantity, wanted), species.stock_qty)
    item.save()
    _notify(request, "success", f"{species.common_name}: {item.quantity} back in your cart.")
    return _finish(request, back)
