# Create your models here.
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models, transaction

from finance.models import DepositTransaction
from finance.services import credit_deposit, deduct_deposit


class StoreSetting(models.Model):
    """Singleton-style setting to open/close the hostel store."""

    is_open = models.BooleanField(default=True)
    closed_message = models.CharField(
        max_length=255,
        blank=True,
        default="The hostel store is currently closed. Please check back later.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Store setting"
        verbose_name_plural = "Store settings"

    def __str__(self):
        return f"Store is {'OPEN' if self.is_open else 'CLOSED'}"

    @classmethod
    def get_solo(cls) -> "StoreSetting":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class StoreProduct(models.Model):
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    stock = models.PositiveIntegerField(default=0)
    image = models.ImageField(
        upload_to="store/products/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(allowed_extensions=["jpg", "jpeg", "png", "webp"])],
    )
    is_available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} (₹{self.price})"


class StoreOrder(models.Model):
    class Status(models.TextChoices):
        PLACED = "PLACED", "Placed"
        DELIVERED = "DELIVERED", "Delivered"
        CANCELLED = "CANCELLED", "Cancelled"

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="store_orders",
    )
    total_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PLACED,
    )
    reference_id = models.CharField(max_length=64, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order #{self.pk} — {self.student.username} (₹{self.total_amount})"

    def _get_reference_id(self) -> str:
        return self.reference_id or f"ORDER-{self.pk}"

    def cancel(self):
        """Option A: Lock order, restock items, and refund deposit once."""
        with transaction.atomic():
            locked = StoreOrder.objects.select_for_update().get(pk=self.pk)
            if locked.status == self.Status.CANCELLED:
                raise ValidationError("Order is already cancelled.")
            if locked.status == self.Status.DELIVERED:
                raise ValidationError("Delivered orders cannot be cancelled.")

            # Restock products safely inside the transaction
            items = locked.items.select_related("product").order_by("product_id")
            for item in items:
                product = StoreProduct.objects.select_for_update().get(pk=item.product_id)
                product.stock += item.quantity
                product.save(update_fields=["stock", "updated_at"])

            ref_id = locked._get_reference_id()
            credit_deposit(
    locked.student,
    locked.total_amount,
    category=DepositTransaction.Category.REFUND,
    reference_id=ref_id,
    description=f"Refund for cancelled order #{locked.pk}",
)

            locked.status = self.Status.CANCELLED
            locked.save(update_fields=["status", "updated_at"])
            self.status = locked.status


class OrderItem(models.Model):
    order = models.ForeignKey(
        StoreOrder,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        StoreProduct,
        on_delete=models.PROTECT,
        related_name="order_items",
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    # Snapshot price so future product price edits never rewrite past orders
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["id"]

    @property
    def line_total(self) -> Decimal:
        return self.unit_price * self.quantity

    def __str__(self):
        return f"{self.quantity} x {self.product.name} @ ₹{self.unit_price}"


def place_store_order(student, cart_items: dict[int, int]) -> StoreOrder:
    """
    Atomic server-side checkout:
    1. Check StoreSetting is open
    2. Lock StoreProduct rows with select_for_update()
    3. Compute Decimal total on server & validate stock
    4. Create StoreOrder + OrderItem (unit_price snapshot) & reduce stock
    5. Deduct deposit via finance.services.deduct_deposit()
       If anything fails, the entire transaction rolls back cleanly.
    """
    if not cart_items:
        raise ValidationError("Your cart is empty.")

    with transaction.atomic():
        setting = StoreSetting.get_solo()
        if not setting.is_open:
            raise ValidationError(setting.closed_message or "Store is currently closed.")

        product_ids = sorted({int(pid) for pid in cart_items.keys()})
        products = {
            p.pk: p
            for p in StoreProduct.objects.select_for_update()
            .filter(pk__in=product_ids)
            .order_by("pk")
        }

        total = Decimal("0.00")
        prepared_items = []

        for raw_pid, raw_qty in cart_items.items():
            pid = int(raw_pid)
            qty = int(raw_qty)
            if qty <= 0:
                raise ValidationError("Quantity must be at least 1.")

            product = products.get(pid)
            if not product or not product.is_available:
                raise ValidationError(f"Product ID {pid} is no longer available.")
            if product.stock < qty:
                raise ValidationError(
                    f"Only {product.stock} left in stock for {product.name}."
                )

            total += product.price * qty
            prepared_items.append((product, qty, product.price))

        order = StoreOrder.objects.create(
            student=student,
            total_amount=total,
            status=StoreOrder.Status.PLACED,
        )
        ref_id = f"ORDER-{order.pk}"

        deduct_deposit(
    student,
    total,
    category=DepositTransaction.Category.STORE,
    reference_id=ref_id,
    description=f"Store order #{order.pk}",
)

        order.reference_id = ref_id
        order.save(update_fields=["reference_id", "updated_at"])

        for product, qty, unit_price in prepared_items:
            OrderItem.objects.create(
                order=order,
                product=product,
                quantity=qty,
                unit_price=unit_price,
            )
            product.stock -= qty
            product.save(update_fields=["stock", "updated_at"])

        return order