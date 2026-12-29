from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models


class FeeRecord(models.Model):
    class FeeType(models.TextChoices):
        HOSTEL = "HOSTEL", "Hostel Fee"
        MESS = "MESS", "Mess Fee"
        EXAM = "EXAM", "Exam Fee"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PARTIAL = "PARTIAL", "Partial"
        PAID = "PAID", "Paid"
        OVERDUE = "OVERDUE", "Overdue"

    student = models.ForeignKey(
        "accounts.StudentProfile",
        on_delete=models.PROTECT,
        related_name="fee_records",
    )
    fee_type = models.CharField(
        max_length=20,
        choices=FeeType.choices,
        default=FeeType.HOSTEL,
    )
    term = models.CharField(max_length=30)  # e.g., "Sem 3 2026-27"
    amount_due = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    amount_paid = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    due_date = models.DateField()
    paid_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    receipt_number = models.CharField(max_length=50, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-due_date", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount_due__gt=0),
                name="fee_amount_due_gt_0",
            ),
            models.CheckConstraint(
                condition=models.Q(amount_paid__gte=0),
                name="fee_amount_paid_gte_0",
            ),
            models.CheckConstraint(
                condition=models.Q(amount_paid__lte=models.F("amount_due")),
                name="fee_paid_lte_due",
            ),
        ]

    @property
    def balance_remaining(self):
        return max(self.amount_due - self.amount_paid, Decimal("0.00"))

    def clean(self):
        super().clean()
        if (
            self.amount_due is not None
            and self.amount_paid is not None
            and self.amount_paid > self.amount_due
        ):
            raise ValidationError(
                {"amount_paid": "Amount paid cannot exceed amount due."}
            )

    def save(self, *args, **kwargs):
        if self.amount_due is not None and self.amount_paid is not None:
            if self.amount_paid >= self.amount_due:
                self.status = self.Status.PAID
            elif self.amount_paid > 0:
                self.status = self.Status.PARTIAL
            elif self.status != self.Status.OVERDUE:
                self.status = self.Status.PENDING
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.student} - {self.get_fee_type_display()} ({self.term})"

class DepositTransaction(models.Model):
    class TxnType(models.TextChoices):
        CREDIT = "CREDIT", "Credit (Added)"
        DEBIT = "DEBIT", "Debit (Deducted)"

    class Category(models.TextChoices):
        INITIAL = "INITIAL", "Initial Deposit"
        TOPUP = "TOPUP", "Deposit Top-Up"
        REFUND = "REFUND", "Refund"
        TRAVEL_PASS = "TRAVEL_PASS", "Travel Pass"
        STORE = "STORE", "Hostel Store"
        FINE = "FINE", "Fine / Penalty"
        OTHER = "OTHER", "Other"

    student = models.ForeignKey(
        "accounts.StudentProfile",
        on_delete=models.PROTECT,
        related_name="deposit_transactions",
    )
    txn_type = models.CharField(max_length=10, choices=TxnType.choices)
    category = models.CharField(max_length=20, choices=Category.choices)
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    balance_after = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.CharField(max_length=255)
    reference_id = models.CharField(
        max_length=80,
        blank=True,
        null=True,
        default=None,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="processed_deposit_txns",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["txn_type", "reference_id"],
                name="unique_txn_type_reference_id",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.reference_id is not None:
            self.reference_id = self.reference_id.strip() or None
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.student} | {self.txn_type} ₹{self.amount} ({self.get_category_display()})"