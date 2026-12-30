from django.contrib import admin, messages
from django.db import transaction
from django.utils import timezone
from django.utils.html import format_html

from .models import (
    CertificateRequest,
    StudentProfile,
    StudentVehicle,
    get_fee_clearance,
)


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
    search_fields = (
        "hostel_id",
        "user__username",
        "user__first_name",
        "user__last_name",
        "room_number",
    )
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


@admin.register(CertificateRequest)
class CertificateRequestAdmin(admin.ModelAdmin):
    list_display = (
        "certificate_number",
        "student",
        "certificate_type",
        "status",
        "fee_cleared",
        "created_at",
        "issued_at",
    )
    list_filter = ("status", "certificate_type")
    search_fields = (
        "certificate_number",
        "student__hostel_id",
        "student__user__username",
        "student__user__first_name",
        "student__user__last_name",
    )
    readonly_fields = (
        "certificate_number",
        "reviewed_by",
        "issued_at",
        "created_at",
        "updated_at",
        "fee_status_summary",
    )
    actions = ("approve_certificates", "reject_certificates")

    @admin.display(boolean=True, description="Fees Cleared")
    def fee_cleared(self, obj):
        return get_fee_clearance(obj.student)["is_cleared"]

    @admin.display(description="Live Fee Status")
    def fee_status_summary(self, obj):
        clearance = get_fee_clearance(obj.student)
        if not clearance["has_records"]:
            return "No fee records found (blocked)"
        if clearance["is_cleared"]:
            return f"Cleared (Paid ₹{clearance['total_paid']:.2f})"
        return f"Pending ₹{clearance['total_pending']:.2f} (blocked)"

    def save_model(self, request, obj, form, change):
        if obj.status == CertificateRequest.Status.APPROVED:
            if obj.reviewed_by is None:
                obj.reviewed_by = request.user
            if obj.issued_at is None:
                obj.issued_at = timezone.now()
            obj.rejection_reason = ""
        super().save_model(request, obj, form, change)
        if (
            obj.status == CertificateRequest.Status.APPROVED
            and not obj.certificate_number
        ):
            obj.certificate_number = f"AH-CERT-{obj.issued_at.year}-{obj.pk:04d}"
            obj.save(update_fields=["certificate_number"])

    @admin.action(description="Approve selected certificate requests (fee-cleared only)")
    def approve_certificates(self, request, queryset):
        approved_count = 0
        skipped_fees = 0
        skipped_already = 0
        now = timezone.now()

        with transaction.atomic():
            locked_qs = (
                queryset.select_for_update()
                .select_related("student")
                .order_by("pk")
            )
            for cert in locked_qs:
                if cert.status == CertificateRequest.Status.APPROVED:
                    skipped_already += 1
                    continue
                if not get_fee_clearance(cert.student)["is_cleared"]:
                    skipped_fees += 1
                    continue
                cert.status = CertificateRequest.Status.APPROVED
                cert.rejection_reason = ""
                cert.reviewed_by = request.user
                cert.issued_at = now
                if not cert.certificate_number:
                    cert.certificate_number = f"AH-CERT-{now.year}-{cert.pk:04d}"
                cert.save(
                    update_fields=[
                        "status",
                        "rejection_reason",
                        "reviewed_by",
                        "issued_at",
                        "certificate_number",
                        "updated_at",
                    ]
                )
                approved_count += 1

        if approved_count:
            self.message_user(
                request,
                f"Approved {approved_count} certificate request(s).",
                level=messages.SUCCESS,
            )
        if skipped_fees:
            self.message_user(
                request,
                f"Skipped {skipped_fees} request(s) due to missing or pending fees.",
                level=messages.WARNING,
            )
        if skipped_already:
            self.message_user(
                request,
                f"Skipped {skipped_already} already-approved request(s).",
                level=messages.INFO,
            )

    @admin.action(description="Reject selected pending certificate requests")
    def reject_certificates(self, request, queryset):
        eligible = queryset.filter(status=CertificateRequest.Status.PENDING)
        default_reason = (
            "Request could not be approved. Please contact the hostel office."
        )
        eligible.filter(rejection_reason="").update(rejection_reason=default_reason)
        rejected_count = eligible.update(
            status=CertificateRequest.Status.REJECTED,
            reviewed_by=request.user,
            updated_at=timezone.now(),
        )
        if rejected_count:
            self.message_user(
                request,
                f"Rejected {rejected_count} pending certificate request(s).",
                level=messages.WARNING,
            )


admin.site.register(StudentVehicle)