"""Tests for the user, event and registration models and their constraints.

Most tests go through the ORM. The last class writes rows with plain SQL
INSERT, so each database constraint is proven on its own, without the
model layer in the way.

Rules R1-R7 are not tested here. They are tested through the service layer
in a later stage.
"""

from datetime import timedelta

from django import forms
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from events.models import Event, Registration


def make_user(username: str, role: str = User.Role.STUDENT, **kwargs) -> User:
    return User.objects.create_user(
        username=username,
        password="a-strong-pass-123",
        role=role,
        **kwargs,
    )


def make_event(organizer: User | None = None, **overrides) -> Event:
    if organizer is None:
        organizer, _ = User.objects.get_or_create(
            username="organizer",
            defaults={"role": User.Role.ORGANIZER},
        )
    start_at = timezone.now() + timedelta(days=7)
    values = {
        "title": "کارگاه جنگو",
        "description": "توضیح",
        "category": Event.Category.WORKSHOP,
        "start_at": start_at,
        "end_at": start_at + timedelta(hours=2),
        "location": "سالن ۱",
        "capacity": 30,
        "organizer": organizer,
    }
    values.update(overrides)
    return Event.objects.create(**values)


class UserRoleTests(TestCase):
    def test_default_role_is_student(self):
        user = User.objects.create_user(username="s1", password="a-strong-pass-123")
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertTrue(user.is_student)
        self.assertFalse(user.is_organizer)

    def test_student_has_no_admin_panel_access(self):
        user = make_user("s2")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_admin_role_grants_admin_panel_access(self):
        user = make_user("a1", role=User.Role.ADMIN)
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.ADMIN)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)

    def test_organizer_role_has_no_admin_panel_access(self):
        user = make_user("o1", role=User.Role.ORGANIZER)
        self.assertTrue(user.is_organizer)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_leaving_admin_role_removes_panel_access(self):
        user = make_user("a2", role=User.Role.ADMIN)
        user.role = User.Role.STUDENT
        user.save()
        user.refresh_from_db()
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_create_superuser_sets_admin_role(self):
        user = User.objects.create_superuser(
            username="root",
            email="root@example.com",
            password="a-strong-pass-123",
        )
        self.assertEqual(user.role, User.Role.ADMIN)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)

    def test_email_is_unique(self):
        make_user("e1", email="same@example.com")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_user("e2", email="same@example.com")

    def test_many_users_can_leave_email_empty(self):
        first = make_user("n1")
        second = make_user("n2")
        self.assertIsNone(first.email)
        self.assertIsNone(second.email)
        self.assertEqual(User.objects.filter(email__isnull=True).count(), 2)

    def test_blank_email_saved_from_a_form_is_stored_as_null(self):
        first = make_user("b1")
        second = make_user("b2")
        for user in (first, second):
            user.email = ""
            user.save()
        self.assertEqual(User.objects.filter(email__isnull=True).count(), 2)

    def test_role_change_with_update_fields_grants_panel_access(self):
        user = make_user("uf1")
        user.role = User.Role.ADMIN
        user.save(update_fields=["role"])
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.ADMIN)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)

    def test_leaving_admin_with_update_fields_removes_panel_access(self):
        user = make_user("uf2", role=User.Role.ADMIN)
        user.role = User.Role.STUDENT
        user.save(update_fields=["role"])
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_set_role_grants_panel_access(self):
        user = make_user("uf3")
        user.set_role(User.Role.ORGANIZER)
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.ORGANIZER)
        self.assertFalse(user.is_staff)
        user.set_role(User.Role.ADMIN)
        user.refresh_from_db()
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)

    def test_set_role_rejects_unknown_role(self):
        user = make_user("uf4")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                user.set_role("wizard")
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.STUDENT)

    def test_queryset_update_of_role_is_blocked(self):
        user = make_user("uf5")
        with self.assertRaises(ValueError):
            User.objects.filter(pk=user.pk).update(role=User.Role.ADMIN)
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertFalse(user.is_staff)

    def test_queryset_update_of_other_fields_still_works(self):
        user = make_user("uf6")
        User.objects.filter(pk=user.pk).update(first_name="سارا")
        user.refresh_from_db()
        self.assertEqual(user.first_name, "سارا")

    def test_role_outside_the_three_values_is_rejected_by_the_database(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_user("uf7", role="wizard")

    def test_every_valid_role_is_accepted(self):
        for index, role in enumerate(User.Role.values):
            user = make_user(f"uf8_{index}", role=role)
            user.refresh_from_db()
            self.assertEqual(user.role, role)

    def test_str_uses_username_without_full_name(self):
        user = make_user("named")
        self.assertEqual(str(user), "named")


class EventModelTests(TestCase):
    def test_defaults(self):
        event = make_event()
        self.assertEqual(event.status, Event.Status.PUBLISHED)
        self.assertEqual(event.confirmed_count, 0)

    def test_end_before_start_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_event(end_at=timezone.now() - timedelta(days=1))

    def test_end_equal_to_start_is_rejected(self):
        start_at = timezone.now() + timedelta(days=1)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_event(start_at=start_at, end_at=start_at)

    def test_capacity_below_one_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_event(capacity=0)

    def test_negative_confirmed_count_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_event(confirmed_count=-1)

    def test_organizer_cannot_be_deleted_while_events_exist(self):
        organizer = make_user("owner", role=User.Role.ORGANIZER)
        make_event(organizer=organizer)
        with self.assertRaises(ProtectedError):
            organizer.delete()

    def test_events_are_ordered_by_start_time(self):
        organizer = make_user("order", role=User.Role.ORGANIZER)
        later = make_event(
            organizer=organizer,
            title="دیرتر",
            start_at=timezone.now() + timedelta(days=9),
            end_at=timezone.now() + timedelta(days=9, hours=1),
        )
        sooner = make_event(
            organizer=organizer,
            title="زودتر",
            start_at=timezone.now() + timedelta(days=2),
            end_at=timezone.now() + timedelta(days=2, hours=1),
        )
        self.assertEqual(list(Event.objects.all()), [sooner, later])

    def test_category_outside_the_list_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_event(category="party")

    def test_status_outside_the_list_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_event(status="draft")

    def test_every_valid_category_is_accepted(self):
        for category in Event.Category.values:
            event = make_event(category=category)
            event.refresh_from_db()
            self.assertEqual(event.category, category)

    def test_organizer_field_lists_only_organizers(self):
        organizer = make_user("form_org", role=User.Role.ORGANIZER)
        student = make_user("form_student")

        class EventOrganizerForm(forms.ModelForm):
            class Meta:
                model = Event
                fields = ["organizer"]

        allowed = EventOrganizerForm().fields["organizer"].queryset
        self.assertIn(organizer, allowed)
        self.assertNotIn(student, allowed)

    def test_str_is_title(self):
        event = make_event(title="سمینار هوش مصنوعی")
        self.assertEqual(str(event), "سمینار هوش مصنوعی")


class RegistrationModelTests(TestCase):
    def setUp(self):
        self.organizer = make_user("org2", role=User.Role.ORGANIZER)
        self.event = make_event(organizer=self.organizer, capacity=2)
        self.student = make_user("st1")

    def test_default_status_is_confirmed(self):
        registration = Registration.objects.create(event=self.event, student=self.student)
        self.assertEqual(registration.status, Registration.Status.CONFIRMED)
        self.assertIsNotNone(registration.created_at)
        self.assertIsNone(registration.cancelled_at)

    def test_two_confirmed_registrations_are_rejected(self):
        Registration.objects.create(event=self.event, student=self.student)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Registration.objects.create(event=self.event, student=self.student)

    def test_waitlisted_and_confirmed_together_are_rejected(self):
        Registration.objects.create(
            event=self.event,
            student=self.student,
            status=Registration.Status.WAITLISTED,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Registration.objects.create(event=self.event, student=self.student)

    def test_registering_again_after_cancel_is_allowed(self):
        first = Registration.objects.create(event=self.event, student=self.student)
        first.status = Registration.Status.CANCELLED
        first.cancelled_at = timezone.now()
        first.save()
        second = Registration.objects.create(event=self.event, student=self.student)
        self.assertEqual(second.status, Registration.Status.CONFIRMED)
        self.assertEqual(self.event.registrations.count(), 2)

    def test_two_cancelled_rows_are_allowed(self):
        for _ in range(2):
            Registration.objects.create(
                event=self.event,
                student=self.student,
                status=Registration.Status.CANCELLED,
                cancelled_at=timezone.now(),
            )
        self.assertEqual(self.event.registrations.count(), 2)

    def test_cancelled_at_requires_cancelled_status(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Registration.objects.create(
                    event=self.event,
                    student=self.student,
                    status=Registration.Status.CONFIRMED,
                    cancelled_at=timezone.now(),
                )

    def test_same_student_can_join_different_events(self):
        other_event = make_event(organizer=self.organizer, title="رویداد دوم")
        Registration.objects.create(event=self.event, student=self.student)
        Registration.objects.create(event=other_event, student=self.student)
        self.assertEqual(self.student.registrations.count(), 2)

    def test_deleting_the_event_deletes_its_registrations(self):
        Registration.objects.create(event=self.event, student=self.student)
        self.event.delete()
        self.assertEqual(Registration.objects.count(), 0)

    def test_status_outside_the_list_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Registration.objects.create(
                    event=self.event,
                    student=self.student,
                    status="pending",
                )

    def test_waiting_order_follows_created_at_not_id(self):
        second = make_user("st2")
        earlier = Registration.objects.create(
            event=self.event,
            student=self.student,
            status=Registration.Status.WAITLISTED,
        )
        later = Registration.objects.create(
            event=self.event,
            student=second,
            status=Registration.Status.WAITLISTED,
        )
        Registration.objects.filter(pk=later.pk).update(
            created_at=timezone.now() + timedelta(minutes=5)
        )
        waiting = list(
            Registration.objects.filter(
                event=self.event, status=Registration.Status.WAITLISTED
            )
        )
        self.assertEqual(waiting, [earlier, later])

    def test_str_shows_student_event_and_status(self):
        registration = Registration.objects.create(event=self.event, student=self.student)
        self.assertIn("st1", str(registration))
        self.assertIn("کارگاه جنگو", str(registration))


# --- Raw SQL inserts -------------------------------------------------------
# These statements skip the models, so only the database can stop a bad row.

INSERT_USER = """
    INSERT INTO accounts_user
        (password, last_login, is_superuser, username, first_name, last_name,
         email, is_staff, is_active, date_joined, role)
    VALUES ('x', NULL, 0, %s, '', '', NULL, 0, 1, %s, %s)
"""

INSERT_EVENT = """
    INSERT INTO events_event
        (title, description, category, start_at, end_at, location, capacity,
         confirmed_count, status, organizer_id)
    VALUES ('رویداد', '', %s, %s, %s, 'سالن', %s, %s, %s, %s)
"""

INSERT_REGISTRATION = """
    INSERT INTO events_registration
        (event_id, student_id, status, created_at, cancelled_at)
    VALUES (%s, %s, %s, %s, %s)
"""


def sql_time(days: int = 0, hours: int = 0) -> str:
    """Return a timestamp string that SQLite accepts in a plain INSERT."""
    moment = timezone.now() + timedelta(days=days, hours=hours)
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def run_sql(sql: str, params: list) -> None:
    """Send one INSERT to the database. A savepoint keeps the test usable."""
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(sql, params)


class RawSqlConstraintTests(TestCase):
    """Every constraint must reject a bad row that comes from plain SQL."""

    def setUp(self):
        self.organizer = make_user("raw_org", role=User.Role.ORGANIZER)
        self.student = make_user("raw_st")
        self.event = make_event(organizer=self.organizer, capacity=5)

    def assert_sql_rejected(self, sql: str, params: list) -> None:
        with self.assertRaises(IntegrityError):
            run_sql(sql, params)

    # A correct row must pass, or every test below could pass for the wrong reason.
    def test_valid_rows_are_accepted_by_plain_sql(self):
        run_sql(INSERT_USER, ["raw_ok_user", sql_time(), User.Role.ORGANIZER])
        run_sql(
            INSERT_EVENT,
            [
                Event.Category.SEMINAR,
                sql_time(days=3),
                sql_time(days=3, hours=2),
                10,
                0,
                Event.Status.PUBLISHED,
                self.organizer.pk,
            ],
        )
        event_id = Event.objects.order_by("-pk").first().pk
        run_sql(
            INSERT_REGISTRATION,
            [event_id, self.student.pk, Registration.Status.CONFIRMED, sql_time(), None],
        )
        self.assertTrue(User.objects.filter(username="raw_ok_user").exists())

    def test_raw_insert_user_role_valid(self):
        self.assert_sql_rejected(INSERT_USER, ["raw_bad_role", sql_time(), "wizard"])

    def test_raw_insert_event_end_after_start(self):
        self.assert_sql_rejected(
            INSERT_EVENT,
            [
                Event.Category.TRIP,
                sql_time(days=3, hours=2),
                sql_time(days=3),
                10,
                0,
                Event.Status.PUBLISHED,
                self.organizer.pk,
            ],
        )

    def test_raw_insert_event_category_valid(self):
        self.assert_sql_rejected(
            INSERT_EVENT,
            [
                "party",
                sql_time(days=3),
                sql_time(days=3, hours=2),
                10,
                0,
                Event.Status.PUBLISHED,
                self.organizer.pk,
            ],
        )

    def test_raw_insert_event_status_valid(self):
        self.assert_sql_rejected(
            INSERT_EVENT,
            [
                Event.Category.OTHER,
                sql_time(days=3),
                sql_time(days=3, hours=2),
                10,
                0,
                "draft",
                self.organizer.pk,
            ],
        )

    def test_raw_insert_event_capacity_at_least_one(self):
        self.assert_sql_rejected(
            INSERT_EVENT,
            [
                Event.Category.OTHER,
                sql_time(days=3),
                sql_time(days=3, hours=2),
                0,
                0,
                Event.Status.PUBLISHED,
                self.organizer.pk,
            ],
        )

    def test_raw_insert_event_confirmed_count_not_negative(self):
        self.assert_sql_rejected(
            INSERT_EVENT,
            [
                Event.Category.OTHER,
                sql_time(days=3),
                sql_time(days=3, hours=2),
                10,
                -1,
                Event.Status.PUBLISHED,
                self.organizer.pk,
            ],
        )

    def test_raw_insert_registration_status_valid(self):
        self.assert_sql_rejected(
            INSERT_REGISTRATION,
            [self.event.pk, self.student.pk, "pending", sql_time(), None],
        )

    def test_raw_insert_registration_cancelled_at_only_when_cancelled(self):
        self.assert_sql_rejected(
            INSERT_REGISTRATION,
            [
                self.event.pk,
                self.student.pk,
                Registration.Status.CONFIRMED,
                sql_time(),
                sql_time(),
            ],
        )

    def test_raw_insert_unique_active_registration(self):
        params = [self.event.pk, self.student.pk, Registration.Status.CONFIRMED, sql_time(), None]
        run_sql(INSERT_REGISTRATION, params)
        self.assert_sql_rejected(INSERT_REGISTRATION, params)
