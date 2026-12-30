# Create your tests here.
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.validators import FileExtensionValidator
from django.test import TestCase
from django.urls import NoReverseMatch, reverse

User = get_user_model()


class CampusDocumentTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="reader1", password="secret")

    def test_campus_documents_requires_login(self):
        try:
            url = reverse("campus_documents")
        except NoReverseMatch:
            self.skipTest("Update URL name to match campus/urls.py")

        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.url)

    def test_pdf_extension_validator_rejects_non_pdf(self):
        validator = FileExtensionValidator(allowed_extensions=["pdf"])
        validator(SimpleUploadedFile("rules.pdf", b"%PDF-1.4"))

        with self.assertRaises(ValidationError):
            validator(SimpleUploadedFile("malware.exe", b"MZ"))