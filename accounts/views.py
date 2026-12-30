from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect, render

from .forms import ICardPhotoUploadForm
from .models import StudentProfile


@login_required
def dashboard(request):
    profile = getattr(request.user, 'studentprofile', None)
    vehicles = profile.vehicles.filter(is_active=True) if profile else []

    context = {
        'profile': profile,
        'vehicles': vehicles,
    }
    return render(request, 'accounts/dashboard.html', context)


@login_required
def colleagues_list(request):
    query = request.GET.get("q", "").strip()
    college = request.GET.get("college", "").strip()
    branch = request.GET.get("branch", "").strip()

    base_qs = (
        StudentProfile.objects.filter(is_active=True)
        .exclude(user=request.user)
        .select_related("user")
    )

    colleges = (
        base_qs.order_by("college")
        .values_list("college", flat=True)
        .distinct()
    )
    branches = (
        base_qs.order_by("branch")
        .values_list("branch", flat=True)
        .distinct()
    )

    filtered_qs = base_qs.only(
        "id",
        "hostel_id",
        "college",
        "branch",
        "room_number",
        "bed_label",
        "academic_session",
        "academic_status",
        "user__first_name",
        "user__last_name",
        "user__username",
    )

    if query:
        filtered_qs = filtered_qs.filter(
            Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__username__icontains=query)
            | Q(hostel_id__icontains=query)
            | Q(room_number__icontains=query)
            | Q(college__icontains=query)
            | Q(branch__icontains=query)
        )
    if college:
        filtered_qs = filtered_qs.filter(college=college)
    if branch:
        filtered_qs = filtered_qs.filter(branch=branch)

    filtered_qs = filtered_qs.order_by("room_number", "hostel_id")

    paginator = Paginator(filtered_qs, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    # Pass an explicit allowlist of public fields to prevent accidental leakage
    colleagues = [
        {
            "hostel_id": p.hostel_id,
            "full_name": p.user.get_full_name() or p.user.username,
            "college": p.college,
            "branch": p.branch,
            "room_number": p.room_number,
            "bed_label": p.bed_label,
            "academic_session": p.academic_session,
            "academic_status": p.academic_status,
            "academic_status_label": p.get_academic_status_display(),
        }
        for p in page_obj.object_list
    ]

    query_params = request.GET.copy()
    query_params.pop("page", None)

    context = {
        "colleagues": colleagues,
        "page_obj": page_obj,
        "query": query,
        "selected_college": college,
        "selected_branch": branch,
        "colleges": colleges,
        "branches": branches,
        "total_count": paginator.count,
        "query_string": query_params.urlencode(),
    }
    return render(request, "accounts/colleagues.html", context)


@login_required
def icard_detail(request):
    student = (
        StudentProfile.objects.select_related("user")
        .filter(user=request.user)
        .first()
    )
    if student is None:
        return render(
            request,
            "accounts/icard.html",
            {"student": None, "form": None, "can_upload": False},
        )

    can_upload = student.is_active and student.icard_status != "APPROVED"
    form = None

    if request.method == "POST":
        if not student.is_active:
            messages.error(request, "Inactive profiles cannot upload an I-Card photo.")
            return redirect("icard_detail")

        with transaction.atomic():
            locked = StudentProfile.objects.select_for_update().get(pk=student.pk)
            if not locked.is_active:
                messages.error(request, "Inactive profiles cannot upload an I-Card photo.")
                return redirect("icard_detail")
            if locked.icard_status == "APPROVED":
                messages.error(
                    request,
                    "Your I-Card is already approved. Contact the hostel office to change your photo.",
                )
                return redirect("icard_detail")

            form = ICardPhotoUploadForm(request.POST, request.FILES, instance=locked)
            if form.is_valid():
                updated = form.save(commit=False)
                updated.icard_status = "PENDING"
                updated.icard_rejection_reason = ""
                updated.save(
                    update_fields=[
                        "icard_photo",
                        "icard_status",
                        "icard_rejection_reason",
                    ]
                )
                messages.success(
                    request,
                    "I-Card photo uploaded and submitted for warden review.",
                )
                return redirect("icard_detail")

        # Reload persisted DB state so a rejected upload never alters the preview image
        student = StudentProfile.objects.select_related("user").get(pk=student.pk)
        can_upload = student.is_active and student.icard_status != "APPROVED"
    elif can_upload:
        form = ICardPhotoUploadForm(instance=student)

    return render(
        request,
        "accounts/icard.html",
        {"student": student, "form": form, "can_upload": can_upload},
    )


@login_required
def icard_print(request):
    student = (
        StudentProfile.objects.select_related("user")
        .filter(user=request.user)
        .first()
    )
    if student is None:
        messages.error(request, "No student profile is linked to this account.")
        return redirect("icard_detail")
    if not student.is_active:
        messages.error(request, "Inactive profiles cannot view a printable I-Card.")
        return redirect("icard_detail")
    if student.icard_status != "APPROVED" or not student.icard_photo:
        messages.error(
            request,
            "Your digital I-Card will be available to print once approved by the hostel office.",
        )
        return redirect("icard_detail")

    return render(request, "accounts/icard_print.html", {"student": student})