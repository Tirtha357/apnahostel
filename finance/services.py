from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from accounts.models import StudentProfile

from .models import DepositTransaction


class InsufficientDepositError(ValueError):
    """Raised when a student's deposit balance is too low for a deduction."""


class DuplicateTransactionError(ValueError):
    """Raised when a reference_id is reused with conflicting transaction details."""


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


def _normalize_reference_id(reference_id):
    if reference_id is None:
        return None
    cleaned = str(reference_id).strip()
    return cleaned or None


def _get_existing_txn(txn_type, ref_id, profile, amount_dec, category):
    if ref_id is None:
        return None
    existing = DepositTransaction.objects.filter(
        txn_type=txn_type,
        reference_id=ref_id,
    ).first()
    if existing is None:
        return None
    if (
        existing.student_id == profile.pk
        and existing.amount == amount_dec
        and existing.category == category
    ):
        return existing
    raise DuplicateTransactionError(
        f"Reference ID '{ref_id}' is already used by a different {txn_type} transaction."
    )


@transaction.atomic
def deduct_deposit(
    student_profile,
    amount,
    category,
    description,
    reference_id="",
    created_by=None,
):
    """Atomically deduct funds once per reference_id and record a DEBIT ledger entry."""
    amount_dec = _to_money(amount)
    _validate_category(category)
    ref_id = _normalize_reference_id(reference_id)

    profile = StudentProfile.objects.select_for_update().get(pk=student_profile.pk)
    existing = _get_existing_txn(
        DepositTransaction.TxnType.DEBIT, ref_id, profile, amount_dec, category
    )
    if existing is not None:
        return existing

    if profile.deposit_balance < amount_dec:
        raise InsufficientDepositError(
            f"Insufficient deposit balance. Available: ₹{profile.deposit_balance}, "
            f"required: ₹{amount_dec}."
        )

    try:
        with transaction.atomic():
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
                reference_id=ref_id,
                created_by=created_by,
            )
    except IntegrityError as exc:
        raise DuplicateTransactionError(
            f"Reference ID '{ref_id}' is already used by another DEBIT transaction."
        ) from exc


@transaction.atomic
def credit_deposit(
    student_profile,
    amount,
    category,
    description,
    reference_id="",
    created_by=None,
):
    """Atomically add funds once per reference_id and record a CREDIT ledger entry."""
    amount_dec = _to_money(amount)
    _validate_category(category)
    ref_id = _normalize_reference_id(reference_id)

    profile = StudentProfile.objects.select_for_update().get(pk=student_profile.pk)
    existing = _get_existing_txn(
        DepositTransaction.TxnType.CREDIT, ref_id, profile, amount_dec, category
    )
    if existing is not None:
        return existing

    try:
        with transaction.atomic():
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
                reference_id=ref_id,
                created_by=created_by,
            )
    except IntegrityError as exc:
        raise DuplicateTransactionError(
            f"Reference ID '{ref_id}' is already used by another CREDIT transaction."
        ) from exc