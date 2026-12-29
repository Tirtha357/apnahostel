from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import render

from accounts.models import StudentProfile

from .models import DepositTransaction, FeeRecord


@login_required
def finance_overview(request):
    profile = StudentProfile.objects.filter(user=request.user).first()
    if profile is None:
        return render(
            request,
            "finance/overview.html",
            {"missing_profile": True},
        )

    fee_records = FeeRecord.objects.filter(student=profile).order_by(
        "-due_date", "-created_at"
    )
    totals = fee_records.aggregate(
        total_due=Sum("amount_due"),
        total_paid=Sum("amount_paid"),
    )
    total_due = totals["total_due"] or Decimal("0.00")
    total_paid = totals["total_paid"] or Decimal("0.00")
    total_remaining = max(total_due - total_paid, Decimal("0.00"))

    transactions = DepositTransaction.objects.filter(student=profile).order_by(
        "-created_at", "-id"
    )

    context = {
        "missing_profile": False,
        "profile": profile,
        "fee_records": fee_records,
        "transactions": transactions,
        "total_due": total_due,
        "total_paid": total_paid,
        "total_remaining": total_remaining,
    }
    return render(request, "finance/overview.html", context)