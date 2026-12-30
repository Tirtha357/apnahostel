# Create your models here.
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import StudentProfile
from finance.models import DepositTransaction
from finance.services import credit_deposit, deduct_deposit


class TransportPoll(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_transport_polls",
    )
    opens_at = models.DateTimeField(default=timezone.now)
    closes_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def is_open(self) -> bool:
        now = timezone.now()
        if not self.is_active:
            return False
        if self.opens_at and now < self.opens_at:
            return False
        if self.closes_at and now > self.closes_at:
            return False
        return True


class PollOption(models.Model):
    poll = models.ForeignKey(
        TransportPoll,
        on_delete=models.CASCADE,
        related_name="options",
    )
    label = models.CharField(max_length=150)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.poll.title} — {self.label}"


class TransportPollVote(models.Model):
    poll = models.ForeignKey(
        TransportPoll,
        on_delete=models.CASCADE,
        related_name="votes",
    )
    option = models.ForeignKey(
        PollOption,
        on_delete=models.CASCADE,
        related_name="votes",
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="transport_poll_votes",
    )
    voted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["poll", "student"],
                name="unique_transport_poll_vote_per_student",
            )
        ]

    def clean(self):
        super().clean()
        if self.option_id and self.poll_id and self.option.poll_id != self.poll_id:
            raise ValidationError("Selected option does not belong to this poll.")
        if self.poll_id and not self.poll.is_open:
            raise ValidationError("This poll is currently closed for voting.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.student.username} -> {self.option.label}"


class TravelRegistration(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"

    DEFAULT_PASS_AMOUNT = Decimal("2000.00")

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="travel_registrations",
    )
    route_name = models.CharField(max_length=150)
    pickup_point = models.CharField(max_length=150, blank=True)
    start_date = models.DateField()
    end_date = models.DateField()
    pass_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=DEFAULT_PASS_AMOUNT,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    reference_id = models.CharField(max_length=64, blank=True, editable=False)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.student.username} | {self.route_name} ({self.status})"

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError("End date cannot be earlier than start date.")

        if self.pass_amount is not None and self.pass_amount <= Decimal("0.00"):
            raise ValidationError("Pass amount must be greater than zero.")

        # Python-side overlap check (works identically on SQLite & MySQL)
        if self.student_id and self.start_date and self.end_date:
            if self.status in {self.Status.PENDING, self.Status.APPROVED}:
                overlapping = TravelRegistration.objects.filter(
                    student_id=self.student_id,
                    status__in=[self.Status.PENDING, self.Status.APPROVED],
                ).filter(
                    Q(start_date__lte=self.end_date) & Q(end_date__gte=self.start_date)
                )
                if self.pk:
                    overlapping = overlapping.exclude(pk=self.pk)
                if overlapping.exists():
                    raise ValidationError(
                        "You already have a pending or approved travel pass overlapping these dates."
                    )

    def _get_reference_id(self) -> str:
        return self.reference_id or f"PASS-{self.pk}"

    def approve(self):
        """Option A: Lock row, verify status/overlaps, and debit deposit once."""
        with transaction.atomic():
            locked = TravelRegistration.objects.select_for_update().get(pk=self.pk)
            if locked.status != self.Status.PENDING:
                raise ValidationError(f"Cannot approve pass in '{locked.status}' status.")

            # Re-check overlap inside transaction lock
            locked.clean()

            profile = StudentProfile.objects.get(user=locked.student)
            ref_id = locked._get_reference_id()
            deduct_deposit(
                profile,
                locked.pass_amount,
                category=DepositTransaction.Category.TRAVEL_PASS,
                reference_id=ref_id,
                description=f"Travel pass #{locked.pk} ({locked.route_name})",
                created_by=locked.student,
            )

            locked.status = self.Status.APPROVED
            locked.reference_id = ref_id
            locked.save(update_fields=["status", "reference_id", "updated_at"])
            self.status = locked.status
            self.reference_id = locked.reference_id

    def cancel_or_expire(self, *, expire: bool = False):
        """Option A: Refund deposit if this pass was previously APPROVED."""
        target_status = self.Status.EXPIRED if expire else self.Status.CANCELLED
        with transaction.atomic():
            locked = TravelRegistration.objects.select_for_update().get(pk=self.pk)
            if locked.status in {self.Status.CANCELLED, self.Status.EXPIRED, self.Status.REJECTED}:
                raise ValidationError(f"Pass is already '{locked.status}'.")

            if locked.status == self.Status.APPROVED:
                profile = StudentProfile.objects.get(user=locked.student)
                ref_id = locked._get_reference_id()
                credit_deposit(
                    profile,
                    locked.pass_amount,
                    category=DepositTransaction.Category.REFUND,
                    reference_id=ref_id,
                    description=f"Refund for travel pass #{locked.pk} ({locked.route_name})",
                    created_by=locked.student,
                )

            locked.status = target_status
            locked.save(update_fields=["status", "updated_at"])
            self.status = locked.status