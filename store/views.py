# Create your views here.
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import StoreOrder, StoreProduct, StoreSetting, place_store_order
from finance.services import DuplicateTransactionError, InsufficientDepositError

CART_SESSION_KEY = "store_cart"


def _get_cart(request) -> dict[str, int]:
    raw_cart = request.session.get(CART_SESSION_KEY, {})
    if not isinstance(raw_cart, dict):
        return {}
    cleaned: dict[str, int] = {}
    for pid, qty in raw_cart.items():
        try:
            qty_int = int(qty)
            if qty_int > 0:
                cleaned[str(int(pid))] = qty_int
        except (TypeError, ValueError):
            continue
    return cleaned


def _save_cart(request, cart: dict[str, int]) -> None:
    request.session[CART_SESSION_KEY] = cart
    request.session.modified = True


@login_required
def store_catalog(request):
    setting = StoreSetting.get_solo()
    products = StoreProduct.objects.filter(is_available=True)
    cart = _get_cart(request)

    cart_lines = []
    cart_subtotal = Decimal("0.00")
    cart_count = 0

    if cart:
        product_map = {
            str(p.pk): p
            for p in StoreProduct.objects.filter(pk__in=[int(k) for k in cart.keys()])
        }
        for pid, qty in cart.items():
            product = product_map.get(pid)
            if not product:
                continue
            line_total = product.price * qty
            cart_subtotal += line_total
            cart_count += qty
            cart_lines.append(
                {
                    "product": product,
                    "quantity": qty,
                    "line_total": line_total,
                }
            )

    orders = StoreOrder.objects.filter(student=request.user).prefetch_related("items__product")

    return render(
        request,
        "store/catalog.html",
        {
            "store_setting": setting,
            "products": products,
            "cart_lines": cart_lines,
            "cart_subtotal": cart_subtotal,
            "cart_count": cart_count,
            "orders": orders,
        },
    )


@login_required
@require_POST
def store_cart_add(request, product_id):
    product = get_object_or_404(StoreProduct, pk=product_id, is_available=True)
    try:
        qty = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        qty = 1

    if qty <= 0:
        messages.error(request, "Quantity must be at least 1.")
        return redirect("store_catalog")

    if product.stock <= 0:
        messages.warning(request, f"{product.name} is currently out of stock.")
        return redirect("store_catalog")

    cart = _get_cart(request)
    key = str(product.pk)
    new_qty = min(cart.get(key, 0) + qty, product.stock)
    cart[key] = new_qty
    _save_cart(request, cart)

    messages.success(request, f"Added {product.name} (x{new_qty}) to your cart.")
    return redirect("store_catalog")


@login_required
@require_POST
def store_cart_update(request, product_id):
    cart = _get_cart(request)
    key = str(product_id)

    try:
        qty = int(request.POST.get("quantity", 0))
    except (TypeError, ValueError):
        qty = 0

    if qty <= 0:
        cart.pop(key, None)
        messages.info(request, "Item removed from cart.")
    else:
        product = get_object_or_404(StoreProduct, pk=product_id)
        cart[key] = min(qty, product.stock) if product.stock > 0 else 0
        if cart[key] == 0:
            cart.pop(key, None)
            messages.warning(request, f"{product.name} is out of stock.")
        else:
            messages.success(request, f"Updated {product.name} quantity to {cart[key]}.")

    _save_cart(request, cart)
    return redirect("store_catalog")


@login_required
@require_POST
def store_cart_clear(request):
    _save_cart(request, {})
    messages.info(request, "Your cart has been cleared.")
    return redirect("store_catalog")


@login_required
@require_POST
def store_checkout(request):
    cart = _get_cart(request)
    if not cart:
        messages.warning(request, "Your cart is empty.")
        return redirect("store_catalog")

    try:
        order = place_store_order(request.user, cart)
        _save_cart(request, {})
        messages.success(
            request,
            f"Order #{order.pk} placed! ₹{order.total_amount} deducted from your deposit.",
        )
    except (
        ValidationError,
        ValueError,
        InsufficientDepositError,
        DuplicateTransactionError,
    ) as exc:
        msg = exc.messages[0] if isinstance(exc, ValidationError) else str(exc)
        messages.error(request, f"Checkout failed: {msg}")

    return redirect("store_catalog")


@login_required
@require_POST
def store_order_cancel(request, order_id):
    order = get_object_or_404(StoreOrder, pk=order_id, student=request.user)
    try:
        order.cancel()
        messages.success(
            request,
            f"Order #{order.pk} cancelled. ₹{order.total_amount} refunded and stock restored.",
        )
    except (
        ValidationError,
        ValueError,
        InsufficientDepositError,
        DuplicateTransactionError,
    ) as exc:
        msg = exc.messages[0] if isinstance(exc, ValidationError) else str(exc)
        messages.error(request, msg)

    return redirect("store_catalog")