from django.contrib.auth import views as auth_views
from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('colleagues/', views.colleagues_list, name='colleagues_list'),
    path('icard/', views.icard_detail, name='icard_detail'),
    path('icard/print/', views.icard_print, name='icard_print'),
    path('certificates/', views.certificates_list, name='certificates_list'),
    path('certificates/<int:pk>/print/', views.certificate_print, name='certificate_print'),
    path('login/', auth_views.LoginView.as_view(template_name='accounts/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
]