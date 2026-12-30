# Create your views here.
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import PollOption, TransportPoll, TransportPollVote, TravelRegistration
from finance.services import DuplicateTransactionError, InsufficientDepositError

@login_required
def transport_dashboard(request):
    polls = (
        TransportPoll.objects.filter(is_active=True)
        .prefetch_related("options")
        .annotate(total_votes=Count("votes"))
    )
    voted_poll_ids = set(
        TransportPollVote.objects.filter(student=request.user).values_list("poll_id", flat=True)
    )
    my_passes = TravelRegistration.objects.filter(student=request.user)

    return render(
        request,
        "transport/dashboard.html",
        {
            "polls": polls,
            "voted_poll_ids": voted_poll_ids,
            "my_passes": my_passes,
        },
    )


@login_required
@require_POST
def transport_vote(request, poll_id):
    poll = get_object_or_404(TransportPoll, pk=poll_id)
    option_id = request.POST.get("option")

    if not option_id:
        messages.error(request, "Please select an option before submitting your vote.")
        return redirect("transport_dashboard")

    option = get_object_or_404(PollOption, pk=option_id, poll=poll)

    try:
        TransportPollVote.objects.create(
            poll=poll,
            option=option,
            student=request.user,
        )
        messages.success(request, f"Your vote for '{option.label}' has been recorded!")
    except (ValidationError, IntegrityError) as exc:
        msg = exc.messages[0] if isinstance(exc, ValidationError) else "You have already voted in this poll."
        messages.warning(request, msg)

    return redirect("transport_dashboard")


@login_required
def transport_pass_request(request):
    if request.method == "POST":
        route_name = request.POST.get("route_name", "").strip()
        pickup_point = request.POST.get("pickup_point", "").strip()
        start_date = request.POST.get("start_date")
        end_date = request.POST.get("end_date")
        notes = request.POST.get("notes", "").strip()

        if not route_name or not start_date or not end_date:
            messages.error(request, "Route name, start date, and end date are required.")
            return redirect("transport_dashboard")

        reg = TravelRegistration(
            student=request.user,
            route_name=route_name,
            pickup_point=pickup_point,
            start_date=start_date,
            end_date=end_date,
            notes=notes,
        )
        try:
            reg.full_clean()
            reg.save()
            messages.success(
                request,
                "Travel Pass request submitted! It is now pending warden approval.",
            )
        except ValidationError as exc:
            for err in exc.messages:
                messages.error(request, err)

    return redirect("transport_dashboard")


@login_required
@require_POST
def transport_pass_cancel(request, pass_id):
    reg = get_object_or_404(TravelRegistration, pk=pass_id, student=request.user)
    try:
        reg.cancel_or_expire(expire=False)
        messages.success(request, f"Travel Pass #{reg.pk} has been cancelled.")
    except (
        ValidationError,
        ValueError,
        InsufficientDepositError,
        DuplicateTransactionError,
    ) as exc:
        msg = exc.messages[0] if isinstance(exc, ValidationError) else str(exc)
        messages.error(request, msg)

    return redirect("transport_dashboard")