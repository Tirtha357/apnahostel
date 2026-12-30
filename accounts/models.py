from decimal import Decimal
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models

class StudentProfile(models.Model):
    ICARD_STATUS_CHOICES = [
        ('NOT_UPLOADED', 'Not Uploaded'),
        ('PENDING', 'Pending Review'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]

    ACADEMIC_STATUS_CHOICES = [
        ('RUNNING', 'Running'),
        ('COMPLETED', 'Completed'),
    ]

    # Links 1-to-1 with Django's built-in User (holds username, password, name, email)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='studentprofile')
    hostel_id = models.CharField(max_length=20, unique=True)
    phone = models.CharField(max_length=15)
    parent_phone = models.CharField(max_length=15)
    dob = models.DateField(null=True, blank=True)
    gov_id_number = models.CharField(max_length=30, blank=True)
    category = models.CharField(max_length=30, default='General')

    # College & Room Details
    college = models.CharField(max_length=120)
    branch = models.CharField(max_length=80)
    room_number = models.CharField(max_length=15)
    bed_label = models.CharField(max_length=10)
    academic_session = models.CharField(max_length=20, default='2026-27')
    academic_status = models.CharField(max_length=15, choices=ACADEMIC_STATUS_CHOICES, default='RUNNING')

    # Wallet & ICard
    deposit_balance = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    icard_photo = models.ImageField(upload_to='icards/', null=True, blank=True)
    icard_status = models.CharField(max_length=15, choices=ICARD_STATUS_CHOICES, default='NOT_UPLOADED')
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.hostel_id} - {self.user.get_full_name() or self.user.username}"
    def validate_icard_image_size(file):
        max_bytes = 2 * 1024 * 1024  # 2 MB
        if file and file.size > max_bytes:
            raise ValidationError("I-Card photo must be 2 MB or smaller.")

    # Wallet & ICard
    deposit_balance = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    icard_photo = models.ImageField(
        upload_to='icards/',
        null=True,
        blank=True,
        validators=[
            FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp']),
            validate_icard_image_size,
        ],
    )
    icard_status = models.CharField(
        max_length=15,
        choices=ICARD_STATUS_CHOICES,
        default='NOT_UPLOADED',
    )
    icard_rejection_reason = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    
class StudentVehicle(models.Model):
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='vehicles')
    vehicle_name = models.CharField(max_length=80)
    vehicle_type = models.CharField(max_length=30)
    registration_number = models.CharField(max_length=25)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.vehicle_name} ({self.registration_number})"
def get_fee_clearance(student):
    """Return live fee-clearance summary for a student from finance.FeeRecord."""
    from finance.models import FeeRecord

    records = list(
        FeeRecord.objects.filter(student=student).order_by("due_date", "pk")
    )
    unpaid_records = [
        r
        for r in records
        if r.status != FeeRecord.Status.PAID or r.balance_remaining > Decimal("0.00")
    ]
    paid_records = [
        r
        for r in records
        if r.status == FeeRecord.Status.PAID and r.balance_remaining == Decimal("0.00")
    ]
    total_due = sum((r.amount_due for r in records), Decimal("0.00"))
    total_paid = sum((r.amount_paid for r in records), Decimal("0.00"))
    total_pending = sum((r.balance_remaining for r in unpaid_records), Decimal("0.00"))

    # Require at least one FeeRecord so unbilled profiles do not auto-clear.
    is_cleared = bool(records) and not unpaid_records
    return {
        "is_cleared": is_cleared,
        "has_records": bool(records),
        "total_due": total_due,
        "total_paid": total_paid,
        "total_pending": total_pending,
        "unpaid_records": unpaid_records,
        "paid_records": paid_records,
        "records": records,
    }


class CertificateRequest(models.Model):
    class CertificateType(models.TextChoices):
        BONAFIDE = "BONAFIDE", "Bonafide / Residence Certificate"
        NO_DUES = "NO_DUES", "No Dues Certificate"
        FEE_PAID = "FEE_PAID", "Fee Payment Summary Certificate"
        CHARACTER = "CHARACTER", "Conduct / Character Certificate"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending Review"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name="certificate_requests",
    )
    certificate_type = models.CharField(
        max_length=20,
        choices=CertificateType.choices,
    )
    purpose = models.CharField(max_length=255)
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.PENDING,
    )
    certificate_number = models.CharField(
        max_length=40,
        unique=True,
        null=True,
        blank=True,
    )
    rejection_reason = models.CharField(max_length=255, blank=True)
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_certificates",
    )
    issued_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "certificate_type"],
                condition=models.Q(status="PENDING"),
                name="unique_pending_certificate_per_type",
            ),
        ]

    def clean(self):
        super().clean()
        if self.status == self.Status.APPROVED and self.student_id:
            clearance = get_fee_clearance(self.student)
            if not clearance["is_cleared"]:
                if not clearance["has_records"]:
                    raise ValidationError(
                        {"status": "Cannot approve: no fee records exist for this student."}
                    )
                raise ValidationError(
                    {
                        "status": (
                            f"Cannot approve: pending dues of ₹{clearance['total_pending']:.2f} "
                            "must be cleared first."
                        )
                    }
                )

    def __str__(self):
        return f"{self.student.hostel_id} - {self.get_certificate_type_display()} ({self.status})"