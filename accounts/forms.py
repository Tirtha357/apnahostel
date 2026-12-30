from django import forms

from .models import CertificateRequest, StudentProfile


class ICardPhotoUploadForm(forms.ModelForm):
    class Meta:
        model = StudentProfile
        fields = ["icard_photo"]
        widgets = {
            "icard_photo": forms.FileInput(
                attrs={
                    "class": "form-control",
                    "accept": ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp",
                }
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["icard_photo"].required = True

    def clean_icard_photo(self):
        # Prevent submitting an empty form when a previous file already exists on the instance
        if not self.files.get("icard_photo"):
            raise forms.ValidationError("Please choose a photo file to upload.")
        return self.cleaned_data.get("icard_photo")


class CertificateRequestForm(forms.ModelForm):
    class Meta:
        model = CertificateRequest
        fields = ["certificate_type", "purpose"]
        widgets = {
            "certificate_type": forms.Select(attrs={"class": "form-select"}),
            "purpose": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g., Bank account opening, scholarship, college office",
                }
            ),
        }

    def clean_purpose(self):
        purpose = self.cleaned_data.get("purpose", "").strip()
        if len(purpose) < 3:
            raise forms.ValidationError(
                "Please enter a brief purpose (at least 3 characters)."
            )
        return purpose