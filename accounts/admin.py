from django.contrib import admin
from .models import StudentProfile, StudentVehicle


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ('hostel_id', 'user', 'college', 'room_number', 'deposit_balance', 'icard_status', 'is_active')
    list_filter = ('college', 'icard_status', 'is_active')
    search_fields = ('hostel_id', 'user__username', 'user__first_name', 'college')


@admin.register(StudentVehicle)
class StudentVehicleAdmin(admin.ModelAdmin):
    list_display = ('student', 'vehicle_name', 'vehicle_type', 'registration_number', 'is_active')
    list_filter = ('vehicle_type', 'is_active')