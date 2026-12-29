from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def dashboard(request):
    profile = getattr(request.user, 'studentprofile', None)
    vehicles = profile.vehicles.filter(is_active=True) if profile else []

    context = {
        'profile': profile,
        'vehicles': vehicles,
    }
    return render(request, 'accounts/dashboard.html', context)