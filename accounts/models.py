from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models

class StudentProfile(models.Model):
    ICARD_STATUS_CHOICES = [
        ('NOT_UPLOADED', 'Not Uploaded'),
        ('PENDING', 'Pending Review'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]

    ACADEMIC_STATUS_CHOICES = [
        ('RUNNING', 'Running'),
        ('COMPLETED', 'Completed'),
    ]

    # Links 1-to-1 with Django's built-in User (holds username, password, name, email)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='studentprofile')
    hostel_id = models.CharField(max_length=20, unique=True)
    phone = models.CharField(max_length=15)
    parent_phone = models.CharField(max_length=15)
    dob = models.DateField(null=True, blank=True)
    gov_id_number = models.CharField(max_length=30, blank=True)
    category = models.CharField(max_length=30, default='General')

    # College & Room Details
    college = models.CharField(max_length=120)
    branch = models.CharField(max_length=80)
    room_number = models.CharField(max_length=15)
    bed_label = models.CharField(max_length=10)
    academic_session = models.CharField(max_length=20, default='2026-27')
    academic_status = models.CharField(max_length=15, choices=ACADEMIC_STATUS_CHOICES, default='RUNNING')

    # Wallet & ICard
    deposit_balance = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    icard_photo = models.ImageField(upload_to='icards/', null=True, blank=True)
    icard_status = models.CharField(max_length=15, choices=ICARD_STATUS_CHOICES, default='NOT_UPLOADED')
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.hostel_id} - {self.user.get_full_name() or self.user.username}"
    def validate_icard_image_size(file):
        max_bytes = 2 * 1024 * 1024  # 2 MB
        if file and file.size > max_bytes:
            raise ValidationError("I-Card photo must be 2 MB or smaller.")

    # Wallet & ICard
    deposit_balance = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    icard_photo = models.ImageField(
        upload_to='icards/',
        null=True,
        blank=True,
        validators=[
            FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp']),
            validate_icard_image_size,
        ],
    )
    icard_status = models.CharField(
        max_length=15,
        choices=ICARD_STATUS_CHOICES,
        default='NOT_UPLOADED',
    )
    icard_rejection_reason = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    
class StudentVehicle(models.Model):
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='vehicles')
    vehicle_name = models.CharField(max_length=80)
    vehicle_type = models.CharField(max_length=30)
    registration_number = models.CharField(max_length=25)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.vehicle_name} ({self.registration_number})"