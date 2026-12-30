from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render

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