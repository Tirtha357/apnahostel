from django.urls import path

from . import views

urlpatterns = [
    path("", views.finance_overview, name="finance_overview"),
]