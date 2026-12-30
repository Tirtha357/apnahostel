# Register your models here.
from django.contrib import admin, messages
from django.core.exceptions import ValidationError

from .models import OrderItem, StoreOrder, StoreProduct, StoreSetting
from finance.services import DuplicateTransactionError, InsufficientDepositError

class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product", "quantity", "unit_price", "line_total")
    can_delete = False

    def line_total(self, obj):
        return f"₹{obj.line_total}"
    line_total.short_description = "Line Total"


@admin.register(StoreSetting)
class StoreSettingAdmin(admin.ModelAdmin):
    list_display = ("is_open", "closed_message", "updated_at")
    readonly_fields = ("updated_at",)


@admin.register(StoreProduct)
class StoreProductAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "stock", "is_available", "updated_at")
    list_filter = ("is_available",)
    search_fields = ("name", "description")
    readonly_fields = ("created_at", "updated_at")


@admin.register(StoreOrder)
class StoreOrderAdmin(admin.ModelAdmin):
    list_display = ("id", "student", "total_amount", "status", "reference_id", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("student__username", "reference_id")
    readonly_fields = ("student", "total_amount", "reference_id", "created_at", "updated_at")
    inlines = [OrderItemInline]
    actions = ("cancel_and_refund_orders", "mark_orders_delivered")

    @admin.action(description="Cancel selected orders (restock & refund deposit)")
    def cancel_and_refund_orders(self, request, queryset):
        success = 0
        for order in queryset:
            try:
                order.cancel()
                success += 1
            except (
                ValidationError,
                ValueError,
                InsufficientDepositError,
                DuplicateTransactionError,
            ) as exc:
                self.message_user(
                    request,
                    f"Order #{order.pk} ({order.student.username}): {exc}",
                    level=messages.ERROR,
                )
        if success:
            self.message_user(
                request,
                f"Cancelled and refunded {success} order(s).",
                level=messages.SUCCESS,
            )

    @admin.action(description="Mark selected placed orders as delivered")
    def mark_orders_delivered(self, request, queryset):
        updated = queryset.filter(status=StoreOrder.Status.PLACED).update(
            status=StoreOrder.Status.DELIVERED
        )
        self.message_user(
            request,
            f"Marked {updated} order(s) as delivered.",
            level=messages.SUCCESS,
        )