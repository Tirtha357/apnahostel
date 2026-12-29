from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.models import StudentProfile

from .models import DepositTransaction, FeeRecord
from .services import (
    DuplicateTransactionError,
    InsufficientDepositError,
    credit_deposit,
    deduct_deposit,
)

User = get_user_model()


class FinanceTestMixin:
    def _create_student(self, username, hostel_id, deposit="1000.00"):
        user = User.objects.create_user(
            username=username,
            password="test-password-123",
        )
        profile = StudentProfile.objects.create(
            user=user,
            hostel_id=hostel_id,
            phone="9876543210",
            parent_phone="9876543211",
            dob=date(2006, 1, 15),
            gov_id_number=f"GOV-{hostel_id}",
            college="Sample Engineering College",
            branch="CSE",
            room_number="101",
            deposit_balance=Decimal(deposit),
        )
        return user, profile


class FeeRecordModelTests(FinanceTestMixin, TestCase):
    def setUp(self):
        _, self.profile = self._create_student("fee_student", "AH-001")

    def test_auto_status_transitions(self):
        due = date.today() + timedelta(days=30)
        fee = FeeRecord.objects.create(
            student=self.profile,
            fee_type=FeeRecord.FeeType.HOSTEL,
            term="Sem 3 2026-27",
            amount_due=Decimal("20000.00"),
            amount_paid=Decimal("0.00"),
            due_date=due,
        )
        self.assertEqual(fee.status, FeeRecord.Status.PENDING)
        self.assertEqual(fee.balance_remaining, Decimal("20000.00"))

        fee.amount_paid = Decimal("5000.00")
        fee.save()
        self.assertEqual(fee.status, FeeRecord.Status.PARTIAL)
        self.assertEqual(fee.balance_remaining, Decimal("15000.00"))

        fee.amount_paid = Decimal("20000.00")
        fee.save()
        self.assertEqual(fee.status, FeeRecord.Status.PAID)
        self.assertEqual(fee.balance_remaining, Decimal("0.00"))

    def test_clean_rejects_overpayment(self):
        fee = FeeRecord(
            student=self.profile,
            fee_type=FeeRecord.FeeType.MESS,
            term="Sem 3 2026-27",
            amount_due=Decimal("10000.00"),
            amount_paid=Decimal("12000.00"),
            due_date=date.today(),
        )
        with self.assertRaises(ValidationError):
            fee.clean()


class DepositServiceTests(FinanceTestMixin, TestCase):
    def setUp(self):
        self.user, self.profile = self._create_student(
            "wallet_student", "AH-002", deposit="1000.00"
        )

    def test_credit_deposit_updates_balance_and_ledger(self):
        txn = credit_deposit(
            student_profile=self.profile,
            amount=Decimal("500.00"),
            category=DepositTransaction.Category.TOPUP,
            description="UPI top-up",
            reference_id="TOPUP-1",
            created_by=self.user,
        )
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.deposit_balance, Decimal("1500.00"))
        self.assertEqual(txn.txn_type, DepositTransaction.TxnType.CREDIT)
        self.assertEqual(txn.balance_after, Decimal("1500.00"))

    def test_deduct_deposit_updates_balance_and_ledger(self):
        txn = deduct_deposit(
            student_profile=self.profile,
            amount=150,
            category=DepositTransaction.Category.TRAVEL_PASS,
            description="Monthly bus pass",
            reference_id="PASS-101",
            created_by=self.user,
        )
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.deposit_balance, Decimal("850.00"))
        self.assertEqual(txn.txn_type, DepositTransaction.TxnType.DEBIT)
        self.assertEqual(txn.balance_after, Decimal("850.00"))

    def test_deduct_deposit_blocks_insufficient_balance(self):
        with self.assertRaises(InsufficientDepositError):
            deduct_deposit(
                student_profile=self.profile,
                amount=2500,
                category=DepositTransaction.Category.STORE,
                description="Too expensive item",
            )
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.deposit_balance, Decimal("1000.00"))
        self.assertEqual(DepositTransaction.objects.count(), 0)

    def test_invalid_amounts_rejected(self):
        for bad_amount in (0, -50, "12.345"):
            with self.assertRaises(ValidationError):
                credit_deposit(
                    student_profile=self.profile,
                    amount=bad_amount,
                    category=DepositTransaction.Category.TOPUP,
                    description="Invalid amount test",
                )

    def test_deduct_deposit_idempotent_on_same_reference_id(self):
        first = deduct_deposit(
            student_profile=self.profile,
            amount=Decimal("200.00"),
            category=DepositTransaction.Category.TRAVEL_PASS,
            description="Monthly travel pass",
            reference_id="PASS-101",
            created_by=self.user,
        )
        second = deduct_deposit(
            student_profile=self.profile,
            amount=Decimal("200.00"),
            category=DepositTransaction.Category.TRAVEL_PASS,
            description="Monthly travel pass",
            reference_id="PASS-101",
            created_by=self.user,
        )
        self.profile.refresh_from_db()
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(self.profile.deposit_balance, Decimal("800.00"))
        self.assertEqual(DepositTransaction.objects.count(), 1)

    def test_duplicate_reference_conflict_and_refund_allowed(self):
        deduct_deposit(
            student_profile=self.profile,
            amount=Decimal("200.00"),
            category=DepositTransaction.Category.TRAVEL_PASS,
            description="Monthly travel pass",
            reference_id="PASS-202",
        )
        with self.assertRaises(DuplicateTransactionError):
            deduct_deposit(
                student_profile=self.profile,
                amount=Decimal("300.00"),
                category=DepositTransaction.Category.TRAVEL_PASS,
                description="Wrong duplicate amount",
                reference_id="PASS-202",
            )
        refund = credit_deposit(
            student_profile=self.profile,
            amount=Decimal("200.00"),
            category=DepositTransaction.Category.REFUND,
            description="Cancelled travel pass refund",
            reference_id="PASS-202",
        )
        self.profile.refresh_from_db()
        self.assertEqual(refund.txn_type, DepositTransaction.TxnType.CREDIT)
        self.assertEqual(self.profile.deposit_balance, Decimal("1000.00"))

    def test_blank_reference_ids_allowed_multiple_times(self):
        credit_deposit(
            student_profile=self.profile,
            amount=Decimal("100.00"),
            category=DepositTransaction.Category.TOPUP,
            description="Cash top-up 1",
            reference_id="",
        )
        credit_deposit(
            student_profile=self.profile,
            amount=Decimal("150.00"),
            category=DepositTransaction.Category.TOPUP,
            description="Cash top-up 2",
            reference_id="   ",
        )
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.deposit_balance, Decimal("1250.00"))
        self.assertEqual(
            DepositTransaction.objects.filter(reference_id__isnull=True).count(), 2
        )


class FinanceOverviewViewTests(FinanceTestMixin, TestCase):
    def setUp(self):
        self.user_a, self.profile_a = self._create_student(
            "student_a", "AH-101", deposit="750.00"
        )
        self.user_b, self.profile_b = self._create_student(
            "student_b", "AH-102", deposit="900.00"
        )
        FeeRecord.objects.create(
            student=self.profile_a,
            fee_type=FeeRecord.FeeType.HOSTEL,
            term="Sem 3 2026-27",
            amount_due=Decimal("20000.00"),
            amount_paid=Decimal("5000.00"),
            due_date=date.today() + timedelta(days=15),
        )
        FeeRecord.objects.create(
            student=self.profile_b,
            fee_type=FeeRecord.FeeType.MESS,
            term="Secret B Term",
            amount_due=Decimal("9000.00"),
            amount_paid=Decimal("0.00"),
            due_date=date.today() + timedelta(days=15),
        )
        self.url = reverse("finance_overview")

    def test_anonymous_user_redirected_to_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url.lower())

    def test_student_sees_only_own_records(self):
        self.client.force_login(self.user_a)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sem 3 2026-27")
        self.assertContains(response, "750.00")
        self.assertNotContains(response, "Secret B Term")

    def test_user_without_profile_sees_friendly_warning(self):
        no_profile_user = User.objects.create_user(
            username="no_profile_user",
            password="test-password-123",
        )
        self.client.force_login(no_profile_user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["missing_profile"])