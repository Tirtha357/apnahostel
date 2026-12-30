from django.contrib import admin, messages
from django.utils.html import format_html

from .models import StudentProfile, StudentVehicle


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = (
        "hostel_id",
        "user",
        "college",
        "branch",
        "room_number",
        "icard_status",
        "is_active",
    )
    list_filter = ("icard_status", "academic_status", "is_active", "college", "branch")
    search_fields = ("hostel_id", "user__username", "user__first_name", "user__last_name", "room_number")
    readonly_fields = ("icard_preview",)
    actions = ("approve_icards", "reject_icards")

    @admin.display(description="I-Card Photo Preview")
    def icard_preview(self, obj):
        if obj.icard_photo:
            return format_html(
                '<img src="{}" style="max-height:160px; border-radius:8px; border:1px solid #dee2e6;" />',
                obj.icard_photo.url,
            )
        return "No photo uploaded"

    @admin.action(description="Approve selected I-Cards (with uploaded photo)")
    def approve_icards(self, request, queryset):
        eligible = queryset.exclude(icard_photo="").exclude(icard_photo__isnull=True)
        approved_count = eligible.update(
            icard_status="APPROVED",
            icard_rejection_reason="",
        )
        skipped_count = queryset.count() - approved_count
        if approved_count:
            self.message_user(
                request,
                f"Approved {approved_count} I-Card(s).",
                level=messages.SUCCESS,
            )
        if skipped_count:
            self.message_user(
                request,
                f"Skipped {skipped_count} student(s) with no uploaded photo.",
                level=messages.WARNING,
            )

    @admin.action(description="Reject selected I-Cards")
    def reject_icards(self, request, queryset):
        eligible = queryset.exclude(icard_status="NOT_UPLOADED")
        default_reason = "Please re-upload a clear passport-size photo."
        eligible.filter(icard_rejection_reason="").update(
            icard_rejection_reason=default_reason
        )
        rejected_count = eligible.update(icard_status="REJECTED")
        if rejected_count:
            self.message_user(
                request,
                f"Rejected {rejected_count} I-Card(s).",
                level=messages.WARNING,
            )


admin.site.register(StudentVehicle)