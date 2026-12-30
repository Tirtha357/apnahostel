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