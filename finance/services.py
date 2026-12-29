from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import StudentProfile

from .models import DepositTransaction


class InsufficientDepositError(ValueError):
    """Raised when a student's deposit balance is too low for a deduction."""


def _to_money(amount):
    try:
        value = Decimal(str(amount))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError("Amount must be a valid number.") from exc

    if not value.is_finite():
        raise ValidationError("Amount must be a finite number.")
    if value <= Decimal("0.00"):
        raise ValidationError("Amount must be greater than zero.")
    if value != value.quantize(Decimal("0.01")):
        raise ValidationError("Amount can have at most 2 decimal places.")
    return value.quantize(Decimal("0.01"))


def _validate_category(category):
    if category not in DepositTransaction.Category.values:
        raise ValidationError(f"Invalid deposit category: {category}")


@transaction.atomic
def deduct_deposit(
    student_profile,
    amount,
    category,
    description,
    reference_id="",
    created_by=None,
):
    """Atomically deduct funds from deposit_balance and record a DEBIT ledger entry."""
    amount_dec = _to_money(amount)
    _validate_category(category)

    profile = StudentProfile.objects.select_for_update().get(pk=student_profile.pk)
    if profile.deposit_balance < amount_dec:
        raise InsufficientDepositError(
            f"Insufficient deposit balance. Available: ₹{profile.deposit_balance}, "
            f"required: ₹{amount_dec}."
        )

    new_balance = profile.deposit_balance - amount_dec
    profile.deposit_balance = new_balance
    profile.save(update_fields=["deposit_balance"])

    return DepositTransaction.objects.create(
        student=profile,
        txn_type=DepositTransaction.TxnType.DEBIT,
        category=category,
        amount=amount_dec,
        balance_after=new_balance,
        description=description,
        reference_id=reference_id,
        created_by=created_by,
    )


@transaction.atomic
def credit_deposit(
    student_profile,
    amount,
    category,
    description,
    reference_id="",
    created_by=None,
):
    """Atomically add funds to deposit_balance and record a CREDIT ledger entry."""
    amount_dec = _to_money(amount)
    _validate_category(category)

    profile = StudentProfile.objects.select_for_update().get(pk=student_profile.pk)
    new_balance = profile.deposit_balance + amount_dec
    profile.deposit_balance = new_balance
    profile.save(update_fields=["deposit_balance"])

    return DepositTransaction.objects.create(
        student=profile,
        txn_type=DepositTransaction.TxnType.CREDIT,
        category=category,
        amount=amount_dec,
        balance_after=new_balance,
        description=description,
        reference_id=reference_id,
        created_by=created_by,
    )