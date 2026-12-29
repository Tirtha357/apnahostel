from django import forms
from django.contrib import admin

from .models import DepositTransaction, FeeRecord
from .services import credit_deposit, deduct_deposit


@admin.register(FeeRecord)
class FeeRecordAdmin(admin.ModelAdmin):
    list_display = (
        "student",
        "fee_type",
        "term",
        "amount_due",
        "amount_paid",
        "status",
        "due_date",
    )
    list_filter = ("fee_type", "status", "term")
    search_fields = (
        "student__hostel_id",
        "student__user__username",
        "term",
        "receipt_number",
    )
    readonly_fields = ("created_at", "updated_at")


class DepositTransactionAdminForm(forms.ModelForm):
    class Meta:
        model = DepositTransaction
        fields = "__all__"
    def clean_reference_id(self):
        value = self.cleaned_data.get("reference_id")
        if value is None:
            return None
        return value.strip() or None
    def clean(self):
        cleaned = super().clean()
        student = cleaned.get("student")
        txn_type = cleaned.get("txn_type")
        amount = cleaned.get("amount")

        if (
            student
            and txn_type == DepositTransaction.TxnType.DEBIT
            and amount is not None
            and student.deposit_balance < amount
        ):
            raise forms.ValidationError(
                f"Insufficient deposit balance (available: ₹{student.deposit_balance})."
            )
        return cleaned


@admin.register(DepositTransaction)
class DepositTransactionAdmin(admin.ModelAdmin):
    form = DepositTransactionAdminForm
    list_display = (
        "student",
        "txn_type",
        "category",
        "amount",
        "balance_after",
        "reference_id",
        "created_at",
    )
    list_filter = ("txn_type", "category")
    search_fields = (
        "student__hostel_id",
        "student__user__username",
        "reference_id",
        "description",
    )
    readonly_fields = ("balance_after", "created_by", "created_at")

    def save_model(self, request, obj, form, change):
        if not change:
            if obj.txn_type == DepositTransaction.TxnType.DEBIT:
                txn = deduct_deposit(
                    student_profile=obj.student,
                    amount=obj.amount,
                    category=obj.category,
                    description=obj.description,
                    reference_id=obj.reference_id,
                    created_by=request.user,
                )
            else:
                txn = credit_deposit(
                    student_profile=obj.student,
                    amount=obj.amount,
                    category=obj.category,
                    description=obj.description,
                    reference_id=obj.reference_id,
                    created_by=request.user,
                )
            obj.__dict__.update(txn.__dict__)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False