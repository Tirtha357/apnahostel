# Create your tests here.
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from accounts.models import StudentProfile
from finance.models import DepositTransaction
from finance.services import credit_deposit

User = get_user_model()


class TransportPollAndPassTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="commuter1", password="secret")
        self.profile, _ = StudentProfile.objects.get_or_create(user=self.user)

    def test_travel_pass_2000_reserve_boundary_math(self):
        # Fee 2400 -> needs 4400 to keep 2000 reserve
        route_fee = Decimal("2400.00")
        min_reserve = Decimal("2000.00")

        credit_deposit(
    self.user,
    Decimal("4399.00"),
    category=DepositTransaction.Category.INITIAL,
    reference_id="TP-LOW",
    description="Initial travel deposit",
)
        self.profile.refresh_from_db()
        self.assertLess(self.profile.deposit_balance, route_fee + min_reserve)

        credit_deposit(
    self.user,
    Decimal("1.00"),
    category=DepositTransaction.Category.TOPUP,
    reference_id="TP-EDGE",
    description="Topup to edge",
)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.deposit_balance, Decimal("4400.00"))

    # TODO: Add poll direction gating, duplicate vote, and PASS-<id> refund/idempotency
    # tests once you confirm your exact TransportPollConfig / TravelRegistration model names.