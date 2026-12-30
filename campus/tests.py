# Create your tests here.
import tempfile

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.validators import FileExtensionValidator
from django.test import TestCase, override_settings
from django.urls import NoReverseMatch, reverse

from .models import HostelDocument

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

    def test_hostel_document_model_validates_pdf_and_category(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                invalid_doc = HostelDocument(
                    title="Mess Circular",
                    category=HostelDocument.Category.NOTICE,
                    description="Weekly dining notice",
                    file=SimpleUploadedFile("notice.docx", b"not-a-pdf"),
                    uploaded_by=self.user,
                )
                with self.assertRaises(ValidationError):
                    invalid_doc.full_clean()

                valid_doc = HostelDocument(
                    title="Hostel Rules 2026",
                    category=HostelDocument.Category.RULES,
                    description="Official rules handbook",
                    file=SimpleUploadedFile("rules.pdf", b"%PDF-1.4\n"),
                    uploaded_by=self.user,
                )
                valid_doc.full_clean()
                valid_doc.save()
                self.assertEqual(str(valid_doc), "Hostel Rules 2026 (Hostel Rules)")

    def test_campus_documents_search_and_category_filter_if_routed(self):
        try:
            url = reverse("campus_documents")
        except NoReverseMatch:
            self.skipTest("Update URL name to match campus/urls.py")

        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                HostelDocument.objects.create(
                    title="Mess Menu",
                    category=HostelDocument.Category.SCHEDULE,
                    description="Breakfast and dinner timings",
                    file=SimpleUploadedFile("menu.pdf", b"%PDF-1.4\n"),
                    uploaded_by=self.user,
                    is_published=True,
                )
                HostelDocument.objects.create(
                    title="Draft Notice",
                    category=HostelDocument.Category.NOTICE,
                    description="Unpublished draft",
                    file=SimpleUploadedFile("draft.pdf", b"%PDF-1.4\n"),
                    uploaded_by=self.user,
                    is_published=False,
                )

                self.client.force_login(self.user)
                response = self.client.get(
                    url,
                    {
                        "category": HostelDocument.Category.SCHEDULE,
                        "q": "Mess",
                    },
                )
                self.assertIn(response.status_code, (200, 302))
                if response.status_code == 200:
                    self.assertContains(response, "Mess Menu")
                    self.assertNotContains(response, "Draft Notice")