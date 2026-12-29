# Register your models here.
from django.contrib import admin, messages
from django.core.exceptions import ValidationError

from .models import PollOption, TransportPoll, TransportPollVote, TravelRegistration
from finance.services import DuplicateTransactionError, InsufficientDepositError

class PollOptionInline(admin.TabularInline):
    model = PollOption
    extra = 2
    min_num = 1


@admin.register(TransportPoll)
class TransportPollAdmin(admin.ModelAdmin):
    list_display = ("title", "is_active", "opens_at", "closes_at", "created_by", "created_at")
    list_filter = ("is_active", "opens_at", "closes_at")
    search_fields = ("title", "description")
    readonly_fields = ("created_at",)
    inlines = [PollOptionInline]

    def save_model(self, request, obj, form, change):
        if not obj.pk and not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(TransportPollVote)
class TransportPollVoteAdmin(admin.ModelAdmin):
    list_display = ("poll", "option", "student", "voted_at")
    list_filter = ("poll", "voted_at")
    search_fields = ("student__username", "poll__title", "option__label")
    readonly_fields = ("voted_at",)


@admin.register(TravelRegistration)
class TravelRegistrationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "student",
        "route_name",
        "start_date",
        "end_date",
        "pass_amount",
        "status",
        "reference_id",
        "created_at",
    )
    list_filter = ("status", "start_date", "end_date", "route_name")
    search_fields = ("student__username", "route_name", "pickup_point", "reference_id")
    readonly_fields = ("reference_id", "created_at", "updated_at")
    actions = ("approve_selected_passes", "cancel_selected_passes", "expire_selected_passes")

    @admin.action(description="Approve selected pending passes (debit deposit)")
    def approve_selected_passes(self, request, queryset):
        success = 0
        for reg in queryset:
            try:
                reg.approve()
                success += 1
            except (
                ValidationError,
                ValueError,
                InsufficientDepositError,
                DuplicateTransactionError,
            ) as exc:
                self.message_user(
                    request,
                    f"Pass #{reg.pk} ({reg.student.username}): {exc}",
                    level=messages.ERROR,
                )
        if success:
            self.message_user(
                request,
                f"Approved {success} travel pass(es).",
                level=messages.SUCCESS,
            )

    @admin.action(description="Cancel selected passes (refund if approved)")
    def cancel_selected_passes(self, request, queryset):
        success = 0
        for reg in queryset:
            try:
                reg.cancel_or_expire(expire=False)
                success += 1
            except (
                ValidationError,
                ValueError,
                InsufficientDepositError,
                DuplicateTransactionError,
            ) as exc:
                self.message_user(
                    request,
                    f"Pass #{reg.pk} ({reg.student.username}): {exc}",
                    level=messages.ERROR,
                )
        if success:
            self.message_user(
                request,
                f"Cancelled {success} travel pass(es).",
                level=messages.SUCCESS,
            )

    @admin.action(description="Mark selected passes as expired (refund if approved)")
    def expire_selected_passes(self, request, queryset):
        success = 0
        for reg in queryset:
            try:
                reg.cancel_or_expire(expire=True)
                success += 1
            except (
                ValidationError,
                ValueError,
                InsufficientDepositError,
                DuplicateTransactionError,
            ) as exc:
                self.message_user(
                    request,
                    f"Pass #{reg.pk} ({reg.student.username}): {exc}",
                    level=messages.ERROR,
                )
        if success:
            self.message_user(
                request,
                f"Expired {success} travel pass(es).",
                level=messages.SUCCESS,
            )