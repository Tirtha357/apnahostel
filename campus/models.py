# Create your models here.
from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models


class HostelDocument(models.Model):
    class Category(models.TextChoices):
        RULES = "RULES", "Hostel Rules"
        NOTICE = "NOTICE", "Notice / Circular"
        FORM = "FORM", "Form / Application"
        SCHEDULE = "SCHEDULE", "Timetable / Schedule"
        OTHER = "OTHER", "Other"

    title = models.CharField(max_length=200)
    category = models.CharField(
        max_length=20,
        choices=Category.choices,
        default=Category.NOTICE,
    )
    description = models.TextField(blank=True)
    file = models.FileField(
        upload_to="campus/documents/",
        validators=[FileExtensionValidator(allowed_extensions=["pdf"])],
        help_text="Upload PDF files only (.pdf).",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_hostel_documents",
    )
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({self.get_category_display()})"