# Create your tests here.
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from accounts.models import StudentProfile
from finance.models import DepositTransaction
from finance.services import credit_deposit, InsufficientDepositError
from store.models import OrderItem, StoreOrder, StoreProduct, StoreSetting, place_store_order

User = get_user_model()


class StoreCheckoutAndCancelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="student1", password="secret")
        self.profile, _ = StudentProfile.objects.get_or_create(user=self.user)
        credit_deposit(
    self.user,
    Decimal("1000.00"),
    category=DepositTransaction.Category.INITIAL,
    reference_id="INIT-1",
    description="Initial test deposit",
)

        self.setting = StoreSetting.get_solo()
        self.setting.is_open = True
        self.setting.save()

        self.p1 = StoreProduct.objects.create(name="Notebook", price=Decimal("100.00"), stock=5, is_available=True)
        self.p2 = StoreProduct.objects.create(name="Pen", price=Decimal("50.00"), stock=10, is_available=True)

    def test_place_order_deducts_snapshots_price_and_decrements_stock(self):
        order = place_store_order(self.user, {self.p1.pk: 2, self.p2.pk: 1})
        self.p1.refresh_from_db()
        self.p2.refresh_from_db()
        self.profile.refresh_from_db()

        self.assertEqual(order.total_amount, Decimal("250.00"))
        self.assertEqual(order.reference_id, f"ORDER-{order.pk}")
        self.assertEqual(self.p1.stock, 3)
        self.assertEqual(self.p2.stock, 9)
        self.assertEqual(self.profile.deposit_balance, Decimal("750.00"))

        item = OrderItem.objects.get(order=order, product=self.p1)
        self.assertEqual(item.unit_price, Decimal("100.00"))

    def test_closed_store_blocks_checkout(self):
        self.setting.is_open = False
        self.setting.save()

        with self.assertRaises(ValidationError):
            place_store_order(self.user, {self.p1.pk: 1})

        self.p1.refresh_from_db()
        self.assertEqual(self.p1.stock, 5)

    def test_insufficient_balance_rolls_back_stock(self):
        expensive = StoreProduct.objects.create(name="Mattress", price=Decimal("5000.00"), stock=2, is_available=True)

        with self.assertRaises((ValidationError, InsufficientDepositError)):
            place_store_order(self.user, {expensive.pk: 1})

        expensive.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(expensive.stock, 2)
        self.assertEqual(self.profile.deposit_balance, Decimal("1000.00"))

    def test_cancel_restocks_refunds_once_and_blocks_double_cancel(self):
        order = place_store_order(self.user, {self.p1.pk: 2})
        order.cancel()

        self.p1.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(order.status if False else StoreOrder.objects.get(pk=order.pk).status, StoreOrder.Status.CANCELLED)
        self.assertEqual(self.p1.stock, 5)
        self.assertEqual(self.profile.deposit_balance, Decimal("1000.00"))

        with self.assertRaises(ValidationError):
            order.cancel()