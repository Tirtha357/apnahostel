from django.urls import path

from . import views

urlpatterns = [
    path("", views.transport_dashboard, name="transport_dashboard"),
    path("polls/<int:poll_id>/vote/", views.transport_vote, name="transport_vote"),
    path("pass/request/", views.transport_pass_request, name="transport_pass_request"),
    path("pass/<int:pass_id>/cancel/", views.transport_pass_cancel, name="transport_pass_cancel"),
]