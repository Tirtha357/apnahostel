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