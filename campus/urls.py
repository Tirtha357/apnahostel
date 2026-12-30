from django.urls import path

from . import views

urlpatterns = [
    path("", views.campus_documents, name="campus_documents"),
]