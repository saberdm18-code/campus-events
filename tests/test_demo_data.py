"""Tests for the seed_demo_data management command."""

from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from accounts.models import User
from events.models import Event, Registration


class SeedDemoDataCommandTests(TestCase):
    def _run(self):
        return call_command("seed_demo_data", stdout=StringIO())

    def test_creates_demo_users_with_correct_roles(self):
        self._run()

        student = User.objects.get(username="demo_student")
        organizer = User.objects.get(username="demo_organizer")
        admin_user = User.objects.get(username="demo_admin")

        self.assertEqual(student.role, User.Role.STUDENT)
        self.assertFalse(student.is_staff)
        self.assertFalse(student.is_superuser)

        self.assertEqual(organizer.role, User.Role.ORGANIZER)
        self.assertFalse(organizer.is_staff)
        self.assertFalse(organizer.is_superuser)

        self.assertEqual(admin_user.role, User.Role.ADMIN)
        self.assertTrue(admin_user.is_staff)
        self.assertTrue(admin_user.is_superuser)

    def test_demo_passwords_work(self):
        self._run()

        for username in ("demo_student", "demo_organizer", "demo_admin"):
            user = User.objects.get(username=username)
            self.assertTrue(user.check_password("DemoPass123!"), username)

    def test_creates_sample_events_registrations_and_waitlist(self):
        self._run()

        self.assertGreaterEqual(Event.objects.count(), 4)
        self.assertTrue(
            Registration.objects.filter(status=Registration.Status.CONFIRMED).exists()
        )
        self.assertTrue(
            Registration.objects.filter(status=Registration.Status.WAITLISTED).exists()
        )
        self.assertTrue(
            Event.objects.filter(status=Event.Status.CANCELLED).exists()
        )

    def test_command_is_idempotent(self):
        self._run()
        before = (
            User.objects.count(),
            Event.objects.count(),
            Registration.objects.count(),
        )
        self._run()
        after = (
            User.objects.count(),
            Event.objects.count(),
            Registration.objects.count(),
        )
        self.assertEqual(before, after)

    def test_does_not_overwrite_existing_password(self):
        User.objects.create_user(username="demo_student", password="OtherPass123!")
        self._run()

        user = User.objects.get(username="demo_student")
        self.assertTrue(user.check_password("OtherPass123!"))

    def test_does_not_create_duplicates_on_repeated_run_for_registrations(self):
        self._run()
        self._run()
        # Each active (student, event) pair appears at most once.
        active_pairs = Registration.objects.filter(
            status__in=Registration.ACTIVE_STATUSES
        ).values_list("student_id", "event_id")
        self.assertEqual(len(active_pairs), len(set(active_pairs)))