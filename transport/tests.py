# Create your tests here.
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from accounts.models import StudentProfile
from finance.models import DepositTransaction
from finance.services import (
    DuplicateTransactionError,
    credit_deposit,
    deduct_deposit,
)

from .models import PollOption, TransportPoll, TransportPollVote, TravelRegistration

User = get_user_model()


class TransportPollAndPassTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="commuter1", password="secret")
        self.profile, created = StudentProfile.objects.get_or_create(
            user=self.user,
            defaults={"hostel_id": "AH-TEST-001"},
        )
        if not created and not self.profile.hostel_id:
            self.profile.hostel_id = "AH-TEST-001"
            self.profile.save(update_fields=["hostel_id"])

        self.user2 = User.objects.create_user(username="commuter2", password="secret")
        self.profile2, created2 = StudentProfile.objects.get_or_create(
            user=self.user2,
            defaults={"hostel_id": "AH-TEST-002"},
        )
        if not created2 and not self.profile2.hostel_id:
            self.profile2.hostel_id = "AH-TEST-002"
            self.profile2.save(update_fields=["hostel_id"])

    def test_travel_pass_2000_reserve_boundary_math(self):
        # Fee 2400 -> needs 4400 to keep 2000 reserve
        route_fee = Decimal("2400.00")
        min_reserve = Decimal("2000.00")

        credit_deposit(
            self.profile,
            Decimal("4399.00"),
            category=DepositTransaction.Category.INITIAL,
            reference_id="TP-LOW",
            description="Initial travel deposit",
        )
        self.profile.refresh_from_db()
        self.assertLess(self.profile.deposit_balance, route_fee + min_reserve)

        credit_deposit(
            self.profile,
            Decimal("1.00"),
            category=DepositTransaction.Category.TOPUP,
            reference_id="TP-EDGE",
            description="Topup to edge",
        )
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.deposit_balance, Decimal("4400.00"))

    def test_pass_reference_id_blocks_duplicate_debit_and_allows_refund_credit(self):
        credit_deposit(
            self.profile,
            Decimal("5000.00"),
            category=DepositTransaction.Category.INITIAL,
            reference_id="TP-INIT",
            description="Initial balance for pass test",
        )
        debit = deduct_deposit(
            self.profile,
            Decimal("2400.00"),
            category=DepositTransaction.Category.TRAVEL_PASS,
            reference_id="PASS-101",
            description="Travel pass debit",
        )
        duplicate = deduct_deposit(
            self.profile,
            Decimal("2400.00"),
            category=DepositTransaction.Category.TRAVEL_PASS,
            reference_id="PASS-101",
            description="Duplicate travel pass debit",
        )
        self.assertEqual(debit.pk, duplicate.pk)

        refund = credit_deposit(
            self.profile,
            Decimal("2400.00"),
            category=DepositTransaction.Category.REFUND,
            reference_id="PASS-101",
            description="Refund for cancelled pass",
        )
        self.assertEqual(refund.txn_type, DepositTransaction.TxnType.CREDIT)

    def test_conflicting_reference_id_raises_duplicate_transaction_error(self):
        credit_deposit(
            self.profile,
            Decimal("5000.00"),
            category=DepositTransaction.Category.INITIAL,
            reference_id="TP-CONFLICT-INIT",
            description="Initial balance",
        )
        deduct_deposit(
            self.profile,
            Decimal("1000.00"),
            category=DepositTransaction.Category.TRAVEL_PASS,
            reference_id="PASS-202",
            description="First pass",
        )
        with self.assertRaises(DuplicateTransactionError):
            deduct_deposit(
                self.profile,
                Decimal("2000.00"),
                category=DepositTransaction.Category.TRAVEL_PASS,
                reference_id="PASS-202",
                description="Mismatched amount same ref",
            )

    def test_poll_voting_blocks_duplicate_cross_poll_and_closed_poll(self):
        now = timezone.now()
        poll_a = TransportPoll.objects.create(
            title="Morning Shuttle",
            opens_at=now - timedelta(hours=1),
            closes_at=now + timedelta(hours=2),
            is_active=True,
        )
        poll_b = TransportPoll.objects.create(
            title="Evening Shuttle",
            opens_at=now - timedelta(hours=1),
            closes_at=now + timedelta(hours=2),
            is_active=True,
        )
        opt_a = PollOption.objects.create(poll=poll_a, label="7:30 AM")
        opt_b = PollOption.objects.create(poll=poll_b, label="6:30 PM")

        TransportPollVote.objects.create(poll=poll_a, option=opt_a, student=self.user)

        # Duplicate vote by same student on same poll fails validation
        with self.assertRaises(ValidationError):
            TransportPollVote.objects.create(poll=poll_a, option=opt_a, student=self.user)

        # Option from another poll fails validation
        with self.assertRaises(ValidationError):
            TransportPollVote.objects.create(poll=poll_a, option=opt_b, student=self.user2)

        # Closed poll rejects vote
        closed_poll = TransportPoll.objects.create(
            title="Closed Route",
            opens_at=now - timedelta(days=2),
            closes_at=now - timedelta(days=1),
            is_active=False,
        )
        closed_opt = PollOption.objects.create(poll=closed_poll, label="Old Slot")
        with self.assertRaises(ValidationError):
            TransportPollVote.objects.create(poll=closed_poll, option=closed_opt, student=self.user2)

    def test_travel_registration_approve_overlap_cancel_and_double_cancel(self):
        credit_deposit(
            self.profile,
            Decimal("5000.00"),
            category=DepositTransaction.Category.INITIAL,
            reference_id="TR-INIT",
            description="Initial balance for registration",
        )
        start = date.today() + timedelta(days=1)
        end = start + timedelta(days=29)

        reg = TravelRegistration.objects.create(
            student=self.user,
            route_name="Campus Express",
            pickup_point="Gate 1",
            start_date=start,
            end_date=end,
            pass_amount=Decimal("2000.00"),
        )
        reg.approve()
        self.profile.refresh_from_db()
        self.assertEqual(reg.status, TravelRegistration.Status.APPROVED)
        self.assertEqual(self.profile.deposit_balance, Decimal("3000.00"))

        # Overlapping pass fails full_clean()
        overlap = TravelRegistration(
            student=self.user,
            route_name="Campus Express",
            pickup_point="Gate 1",
            start_date=start + timedelta(days=5),
            end_date=end + timedelta(days=5),
            pass_amount=Decimal("2000.00"),
        )
        with self.assertRaises(ValidationError):
            overlap.full_clean()

        # Cancel refunds once
        reg.cancel_or_expire()
        self.profile.refresh_from_db()
        self.assertEqual(reg.status, TravelRegistration.Status.CANCELLED)
        self.assertEqual(self.profile.deposit_balance, Decimal("5000.00"))

        # Second cancel is blocked
        with self.assertRaises(ValidationError):
            reg.cancel_or_expire()

    def test_transport_dashboard_route_check(self):
        url = reverse("transport_dashboard")
        response = self.client.get(url)
        self.assertIn(response.status_code, (200, 302))

        self.client.force_login(self.user)
        authed_response = self.client.get(url)
        self.assertIn(authed_response.status_code, (200, 302))