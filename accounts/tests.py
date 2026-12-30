import io
import tempfile

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from finance.models import FeeRecord
from .models import CertificateRequest, StudentProfile
from .models import StudentProfile


class ColleaguesDirectoryTests(TestCase):
    def setUp(self):
        self.me = User.objects.create_user(
            username="me",
            password="pass-1234",
            first_name="Tirtha",
            last_name="Vasoya",
            email="me.private@example.com",
        )
        self.my_profile = StudentProfile.objects.create(
            user=self.me,
            hostel_id="AH-101",
            phone="9000000001",
            parent_phone="9000000002",
            college="LJIET",
            branch="CSE",
            room_number="101",
            bed_label="A",
        )

        self.peer1 = User.objects.create_user(
            username="peer1",
            password="pass-1234",
            first_name="Aarav",
            last_name="Patel",
            email="private.peer@example.com",
        )
        self.peer1_profile = StudentProfile.objects.create(
            user=self.peer1,
            hostel_id="AH-202",
            phone="9988776655",
            parent_phone="8877665544",
            dob=date(2006, 9, 14),
            gov_id_number="AADHAAR-9988-7766",
            category="OBC-UNIQUE",
            college="LJIET",
            branch="CSE",
            room_number="202",
            bed_label="B",
            deposit_balance=Decimal("4321.50"),
        )

        self.peer2 = User.objects.create_user(
            username="peer2",
            password="pass-1234",
            first_name="Meera",
            last_name="Shah",
            email="meera@example.com",
        )
        self.peer2_profile = StudentProfile.objects.create(
            user=self.peer2,
            hostel_id="AH-303",
            phone="9111122222",
            parent_phone="9333344444",
            college="LDCE",
            branch="IT",
            room_number="303",
            bed_label="A",
            academic_status="COMPLETED",
        )

        self.inactive_user = User.objects.create_user(
            username="inactive_peer",
            password="pass-1234",
            first_name="Ghost",
            last_name="Student",
        )
        StudentProfile.objects.create(
            user=self.inactive_user,
            hostel_id="AH-999",
            phone="9555566666",
            parent_phone="9777788888",
            college="LJIET",
            branch="CSE",
            room_number="999",
            bed_label="A",
            is_active=False,
        )
        self.url = reverse("colleagues_list")

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}")

    def test_lists_active_peers_excluding_self_and_inactive(self):
        self.client.force_login(self.me)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Aarav Patel")
        self.assertContains(response, "Meera Shah")
        self.assertNotContains(response, "Tirtha Vasoya")
        self.assertNotContains(response, "Ghost Student")

    def test_hides_private_student_fields(self):
        self.client.force_login(self.me)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        for secret in [
            "9988776655",
            "8877665544",
            "AADHAAR-9988-7766",
            "4321.50",
            "private.peer@example.com",
            "2006-09-14",
            "OBC-UNIQUE",
        ]:
            self.assertNotContains(response, secret)

    def test_search_and_filters(self):
        self.client.force_login(self.me)
        by_room = self.client.get(self.url, {"q": "303"})
        self.assertContains(by_room, "Meera Shah")
        self.assertNotContains(by_room, "Aarav Patel")

        by_branch = self.client.get(self.url, {"college": "LJIET", "branch": "CSE"})
        self.assertContains(by_branch, "Aarav Patel")
        self.assertNotContains(by_branch, "Meera Shah")

    def test_staff_without_studentprofile_can_access(self):
        admin = User.objects.create_superuser(
            username="warden",
            email="warden@example.com",
            password="pass-1234",
        )
        self.client.force_login(admin)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Aarav Patel")



def _make_image(fmt="PNG", ext="png", extra_bytes=0):
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), color="blue").save(buf, format=fmt)
    content = buf.getvalue() + (b"\x00" * extra_bytes)
    return SimpleUploadedFile(
        f"photo.{ext}",
        content,
        content_type=f"image/{ext}",
    )


class ICardWorkflowTests(TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        override = override_settings(MEDIA_ROOT=self._tmpdir.name)
        override.enable()
        self.addCleanup(override.disable)

        self.student_user = User.objects.create_user(
            username="icard_student",
            password="pass-1234",
            first_name="Riya",
            last_name="Desai",
        )
        self.student = StudentProfile.objects.create(
            user=self.student_user,
            hostel_id="AH-401",
            phone="9876543210",
            parent_phone="9123456780",
            gov_id_number="GOV-SECRET-401",
            college="LJIET",
            branch="CSE",
            room_number="401",
            bed_label="B",
        )
        self.admin = User.objects.create_superuser(
            username="icard_admin",
            email="admin@example.com",
            password="pass-1234",
        )
        self.detail_url = reverse("icard_detail")
        self.print_url = reverse("icard_print")

    def test_upload_sets_pending_and_clears_rejection_reason(self):
        self.student.icard_status = "REJECTED"
        self.student.icard_rejection_reason = "Blurry photo"
        self.student.save()

        self.client.force_login(self.student_user)
        response = self.client.post(self.detail_url, {"icard_photo": _make_image()})
        self.assertRedirects(response, self.detail_url)

        self.student.refresh_from_db()
        self.assertEqual(self.student.icard_status, "PENDING")
        self.assertEqual(self.student.icard_rejection_reason, "")
        self.assertTrue(bool(self.student.icard_photo))

    def test_rejects_disallowed_extension_and_oversized_file(self):
        self.client.force_login(self.student_user)

        gif_resp = self.client.post(
            self.detail_url, {"icard_photo": _make_image(fmt="GIF", ext="gif")}
        )
        self.assertEqual(gif_resp.status_code, 200)
        self.assertContains(gif_resp, "not allowed")

        big_resp = self.client.post(
            self.detail_url,
            {"icard_photo": _make_image(extra_bytes=2 * 1024 * 1024 + 100)},
        )
        self.assertEqual(big_resp.status_code, 200)
        self.assertContains(big_resp, "2 MB or smaller")

        self.student.refresh_from_db()
        self.assertEqual(self.student.icard_status, "NOT_UPLOADED")

    def test_print_blocked_until_approved(self):
        self.client.force_login(self.student_user)
        response = self.client.get(self.print_url)
        self.assertRedirects(response, self.detail_url)

    def test_approved_icard_locks_reupload_and_prints_without_secrets(self):
        self.student.icard_photo = _make_image()
        self.student.icard_status = "APPROVED"
        self.student.save()

        self.client.force_login(self.student_user)
        upload_resp = self.client.post(self.detail_url, {"icard_photo": _make_image()})
        self.assertRedirects(upload_resp, self.detail_url)
        self.student.refresh_from_db()
        self.assertEqual(self.student.icard_status, "APPROVED")

        print_resp = self.client.get(self.print_url)
        self.assertEqual(print_resp.status_code, 200)
        self.assertContains(print_resp, "Riya Desai")
        self.assertContains(print_resp, "AH-401")
        self.assertNotContains(print_resp, "GOV-SECRET-401")
        self.assertNotContains(print_resp, "9123456780")

    def test_admin_actions_approve_and_reject_safely(self):
        changelist = reverse("admin:accounts_studentprofile_changelist")
        self.client.force_login(self.admin)

        # Cannot approve a student with no photo
        self.client.post(
            changelist,
            {"action": "approve_icards", "_selected_action": [str(self.student.pk)]},
        )
        self.student.refresh_from_db()
        self.assertEqual(self.student.icard_status, "NOT_UPLOADED")

        # Approve once photo exists
        self.student.icard_photo = _make_image()
        self.student.icard_status = "PENDING"
        self.student.save()
        self.client.post(
            changelist,
            {"action": "approve_icards", "_selected_action": [str(self.student.pk)]},
        )
        self.student.refresh_from_db()
        self.assertEqual(self.student.icard_status, "APPROVED")

        # Reject sets default reason when blank
        self.client.post(
            changelist,
            {"action": "reject_icards", "_selected_action": [str(self.student.pk)]},
        )
        self.student.refresh_from_db()
        self.assertEqual(self.student.icard_status, "REJECTED")
        self.assertTrue(bool(self.student.icard_rejection_reason))

    def test_staff_without_studentprofile_can_open_icard_page(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.detail_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No student profile is linked")
class CertificateWorkflowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="cert_student",
            password="pass-1234",
            first_name="Kiran",
            last_name="Mehta",
        )
        self.student = StudentProfile.objects.create(
            user=self.user,
            hostel_id="AH-501",
            phone="9900112233",
            parent_phone="9800112244",
            gov_id_number="GOV-SECRET-501",
            college="LJIET",
            branch="CSE",
            room_number="501",
            bed_label="A",
            deposit_balance=Decimal("7500.00"),
        )
        self.other_user = User.objects.create_user(
            username="other_cert_student",
            password="pass-1234",
            first_name="Dev",
            last_name="Joshi",
        )
        self.other_student = StudentProfile.objects.create(
            user=self.other_user,
            hostel_id="AH-502",
            phone="9700112233",
            parent_phone="9600112244",
            college="LJIET",
            branch="IT",
            room_number="502",
            bed_label="B",
        )
        self.admin = User.objects.create_superuser(
            username="cert_admin",
            email="certadmin@example.com",
            password="pass-1234",
        )
        self.list_url = reverse("certificates_list")

    def _add_paid_fee(self, student, term="Sem 3 2026-27", amount="12000.00"):
        return FeeRecord.objects.create(
            student=student,
            fee_type=FeeRecord.FeeType.HOSTEL,
            term=term,
            amount_due=Decimal(amount),
            amount_paid=Decimal(amount),
            due_date=date(2026, 7, 15),
            paid_date=date(2026, 7, 10),
            receipt_number="RCPT-001",
        )

    def test_requires_login(self):
        response = self.client.get(self.list_url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.list_url}")

    def test_blocked_when_no_fee_records_exist(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.list_url,
            {"certificate_type": "BONAFIDE", "purpose": "Bank account"},
            follow=True,
        )
        self.assertContains(response, "No fee records found")
        self.assertEqual(CertificateRequest.objects.count(), 0)

    def test_blocked_when_partial_or_overdue_dues_exist(self):
        FeeRecord.objects.create(
            student=self.student,
            fee_type=FeeRecord.FeeType.HOSTEL,
            term="Sem 3 2026-27",
            amount_due=Decimal("10000.00"),
            amount_paid=Decimal("4000.00"),
            due_date=date(2026, 7, 15),
        )
        self.client.force_login(self.user)
        response = self.client.post(
            self.list_url,
            {"certificate_type": "NO_DUES", "purpose": "College clearance"},
            follow=True,
        )
        self.assertContains(response, "6000.00")
        self.assertEqual(CertificateRequest.objects.count(), 0)

    def test_cleared_student_can_request_and_duplicate_pending_blocked(self):
        self._add_paid_fee(self.student)
        self.client.force_login(self.user)

        first = self.client.post(
            self.list_url,
            {"certificate_type": "BONAFIDE", "purpose": "Scholarship"},
        )
        self.assertRedirects(first, self.list_url)
        self.assertEqual(CertificateRequest.objects.count(), 1)

        dup = self.client.post(
            self.list_url,
            {"certificate_type": "BONAFIDE", "purpose": "Duplicate try"},
            follow=True,
        )
        self.assertContains(dup, "already have a pending request")
        self.assertEqual(CertificateRequest.objects.count(), 1)

    def test_admin_action_enforces_fee_gating_and_assigns_number(self):
        self._add_paid_fee(self.student)
        cert = CertificateRequest.objects.create(
            student=self.student,
            certificate_type="FEE_PAID",
            purpose="Tax proof",
        )
        # Add an unpaid fee AFTER request creation to test approval-time re-check
        unpaid = FeeRecord.objects.create(
            student=self.student,
            fee_type=FeeRecord.FeeType.MESS,
            term="Sem 3 Mess",
            amount_due=Decimal("3000.00"),
            amount_paid=Decimal("0.00"),
            due_date=date(2026, 8, 1),
            status=FeeRecord.Status.OVERDUE,
        )

        changelist = reverse("admin:accounts_certificaterequest_changelist")
        self.client.force_login(self.admin)
        self.client.post(
            changelist,
            {"action": "approve_certificates", "_selected_action": [str(cert.pk)]},
        )
        cert.refresh_from_db()
        self.assertEqual(cert.status, "PENDING")
        self.assertIsNone(cert.certificate_number)

        # Clear dues and approve again
        unpaid.amount_paid = Decimal("3000.00")
        unpaid.paid_date = date(2026, 8, 2)
        unpaid.save()

        self.client.post(
            changelist,
            {"action": "approve_certificates", "_selected_action": [str(cert.pk)]},
        )
        cert.refresh_from_db()
        self.assertEqual(cert.status, "APPROVED")
        self.assertTrue(cert.certificate_number.startswith("AH-CERT-"))
        self.assertIsNotNone(cert.issued_at)

    def test_print_checks_ownership_approval_live_dues_and_hides_secrets(self):
        self._add_paid_fee(self.student)
        cert = CertificateRequest.objects.create(
            student=self.student,
            certificate_type="NO_DUES",
            purpose="Exit clearance",
        )
        print_url = reverse("certificate_print", args=[cert.pk])

        # Blocked while pending
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(print_url), self.list_url)

        # Approve via admin action
        self.client.force_login(self.admin)
        changelist = reverse("admin:accounts_certificaterequest_changelist")
        self.client.post(
            changelist,
            {"action": "approve_certificates", "_selected_action": [str(cert.pk)]},
        )

        # Another student cannot print it (404)
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(print_url).status_code, 404)

        # Owner can print cleanly without private fields
        self.client.force_login(self.user)
        ok_resp = self.client.get(print_url)
        self.assertEqual(ok_resp.status_code, 200)
        self.assertContains(ok_resp, "Kiran Mehta")
        self.assertContains(ok_resp, "RCPT-001")
        self.assertNotContains(ok_resp, "GOV-SECRET-501")
        self.assertNotContains(ok_resp, "9800112244")
        self.assertNotContains(ok_resp, "7500.00")

        # New unpaid fee re-blocks printing
        FeeRecord.objects.create(
            student=self.student,
            fee_type=FeeRecord.FeeType.EXAM,
            term="Sem 3 Exam",
            amount_due=Decimal("1500.00"),
            amount_paid=Decimal("0.00"),
            due_date=date(2026, 9, 1),
        )
        self.assertRedirects(self.client.get(print_url), self.list_url)

    def test_staff_without_studentprofile_can_open_certificates_page(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No student profile is linked")