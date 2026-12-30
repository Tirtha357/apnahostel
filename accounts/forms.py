from django import forms

from .models import StudentProfile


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