"""Tests for the service layer: business rules R1-R7.

Every rule has at least one test here. Rules are checked through
`events.services`, never through views.
"""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from events import services
from events.models import Event, Registration
from tests.test_models import make_event


def make_test_user(username: str, role: str = User.Role.STUDENT) -> User:
    """Create a user directly in the database.

    Service tests never check a password, so skipping the password hash
    keeps the suite fast.
    """
    return User.objects.create(username=username, role=role)


class ServiceTestBase(TestCase):
    def setUp(self):
        self.organizer = make_test_user("org", role=User.Role.ORGANIZER)
        self.event = make_event(organizer=self.organizer, capacity=2)
        self.s1 = make_test_user("s1")
        self.s2 = make_test_user("s2")
        self.s3 = make_test_user("s3")
        self.s4 = make_test_user("s4")

    def confirmed_count_in_db(self, event: Event | None = None) -> int:
        event = event or self.event
        return Registration.objects.filter(
            event=event, status=Registration.Status.CONFIRMED
        ).count()

    def assert_count_matches(self, event: Event | None = None) -> None:
        event = event or self.event
        event.refresh_from_db()
        self.assertEqual(event.confirmed_count, self.confirmed_count_in_db(event))

    def assert_rejected(self, message: str, func, *args, **kwargs) -> None:
        """Call a service and check its exact Persian message.

        Plain assertRaisesMessage shows a message with a zero-width
        non-joiner as escape codes, so compare the message list instead.
        """
        with self.assertRaises(ValidationError) as caught:
            func(*args, **kwargs)
        self.assertEqual(caught.exception.messages, [message])


class RuleR1CapacityTests(ServiceTestBase):
    """R1: confirmed registrations never exceed event capacity."""

    def test_confirmed_never_exceeds_capacity(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)
        services.register_for_event(self.s3, self.event)

        self.assert_count_matches()
        self.assertEqual(self.event.confirmed_count, 2)
        self.assertEqual(self.confirmed_count_in_db(), 2)
        self.assertEqual(
            Registration.objects.get(event=self.event, student=self.s3).status,
            Registration.Status.WAITLISTED,
        )

    def test_registration_on_a_full_event_takes_no_seat(self):
        full_event = make_event(organizer=self.organizer, capacity=1)
        services.register_for_event(self.s1, full_event)
        services.register_for_event(self.s2, full_event)

        full_event.refresh_from_db()
        self.assertEqual(full_event.confirmed_count, 1)
        self.assertEqual(self.confirmed_count_in_db(full_event), 1)

    def test_confirmed_count_always_matches_real_rows(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)
        services.register_for_event(self.s3, self.event)
        self.assert_count_matches()

        services.cancel_registration(self.s3, self.event)
        self.assert_count_matches()

        services.cancel_registration(self.s1, self.event)
        self.assert_count_matches()

        services.register_for_event(self.s4, self.event)
        self.assert_count_matches()


class RuleR2WaitingListTests(ServiceTestBase):
    """R2: when an event is full, a new registration goes to the end of the
    waiting list."""

    def test_full_event_sends_new_registration_to_waiting_list(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)
        registration = services.register_for_event(self.s3, self.event)

        self.assertEqual(registration.status, Registration.Status.WAITLISTED)

    def test_waiting_list_order_follows_created_at(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)
        first = services.register_for_event(self.s3, self.event)
        second = services.register_for_event(self.s4, self.event)

        # Move the later row to an earlier time, to prove created_at decides.
        Registration.objects.filter(pk=second.pk).update(
            created_at=timezone.now() - timedelta(hours=1)
        )
        waiting = list(
            Registration.objects.filter(
                event=self.event, status=Registration.Status.WAITLISTED
            )
        )
        self.assertEqual(waiting, [second, first])

    def test_waiting_position_is_one_then_two(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)
        services.register_for_event(self.s3, self.event)
        services.register_for_event(self.s4, self.event)

        self.assertEqual(services.event_seat_state(self.event, self.s3).waiting_position, 1)
        self.assertEqual(services.event_seat_state(self.event, self.s4).waiting_position, 2)
        self.assertIsNone(services.event_seat_state(self.event, self.s1).waiting_position)


class RuleR3PromotionTests(ServiceTestBase):
    """R3: when a confirmed registration is cancelled, the first waiting
    person is confirmed."""

    def test_cancel_confirmed_promotes_first_waiting(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)
        services.register_for_event(self.s3, self.event)
        services.register_for_event(self.s4, self.event)

        services.cancel_registration(self.s2, self.event)

        s3_row = Registration.objects.get(event=self.event, student=self.s3)
        s4_row = Registration.objects.get(event=self.event, student=self.s4)
        self.assertEqual(s3_row.status, Registration.Status.CONFIRMED)
        self.assertEqual(s4_row.status, Registration.Status.WAITLISTED)
        self.assert_count_matches()
        self.assertEqual(self.event.confirmed_count, 2)

    def test_cancel_without_waiting_people_only_frees_a_seat(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)

        services.cancel_registration(self.s1, self.event)

        self.assert_count_matches()
        self.assertEqual(self.event.confirmed_count, 1)

    def test_cancelling_a_waitlisted_row_promotes_nobody(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)
        services.register_for_event(self.s3, self.event)
        services.register_for_event(self.s4, self.event)

        services.cancel_registration(self.s3, self.event)

        s4_row = Registration.objects.get(event=self.event, student=self.s4)
        self.assertEqual(s4_row.status, Registration.Status.WAITLISTED)
        self.assert_count_matches()
        self.assertEqual(self.event.confirmed_count, 2)

    def test_promotion_follows_created_at_not_insert_order(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)
        first_waiting = services.register_for_event(self.s3, self.event)
        second_waiting = services.register_for_event(self.s4, self.event)
        Registration.objects.filter(pk=second_waiting.pk).update(
            created_at=timezone.now() - timedelta(hours=1)
        )

        services.cancel_registration(self.s1, self.event)

        first_waiting.refresh_from_db()
        second_waiting.refresh_from_db()
        self.assertEqual(second_waiting.status, Registration.Status.CONFIRMED)
        self.assertEqual(first_waiting.status, Registration.Status.WAITLISTED)
        self.assert_count_matches()

    def test_freed_seat_can_be_taken_by_a_new_student(self):
        full_event = make_event(organizer=self.organizer, capacity=1)
        services.register_for_event(self.s1, full_event)
        services.cancel_registration(self.s1, full_event)

        registration = services.register_for_event(self.s2, full_event)

        self.assertEqual(registration.status, Registration.Status.CONFIRMED)
        full_event.refresh_from_db()
        self.assertEqual(full_event.confirmed_count, 1)

    def test_promotion_never_passes_capacity_when_the_counter_is_wrong(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)
        services.register_for_event(self.s3, self.event)
        # Make the counter wrong on purpose: higher than capacity.
        Event.objects.filter(pk=self.event.pk).update(confirmed_count=5)

        services.cancel_registration(self.s1, self.event)

        self.event.refresh_from_db()
        self.assertEqual(self.event.confirmed_count, 4)
        row = Registration.objects.get(event=self.event, student=self.s3)
        self.assertEqual(row.status, Registration.Status.WAITLISTED)

    def test_cancel_rolls_back_when_the_counter_is_already_zero(self):
        services.register_for_event(self.s1, self.event)
        Event.objects.filter(pk=self.event.pk).update(confirmed_count=0)

        self.assert_rejected(
            services.EVENT_STATE_CHANGED,
            services.cancel_registration,
            self.s1,
            self.event,
        )
        row = Registration.objects.get(event=self.event, student=self.s1)
        self.assertEqual(row.status, Registration.Status.CONFIRMED)
        self.event.refresh_from_db()
        self.assertEqual(self.event.confirmed_count, 0)


class RuleR4DuplicateTests(ServiceTestBase):
    """R4: a student has at most one active registration per event."""

    def test_second_confirmed_registration_is_rejected(self):
        services.register_for_event(self.s1, self.event)
        self.assert_rejected(
            services.DUPLICATE_REGISTRATION,
            services.register_for_event,
            self.s1,
            self.event,
        )
        self.assert_count_matches()

    def test_second_waitlisted_registration_is_rejected(self):
        full_event = make_event(organizer=self.organizer, capacity=1)
        services.register_for_event(self.s1, full_event)
        services.register_for_event(self.s2, full_event)
        self.assert_rejected(
            services.DUPLICATE_REGISTRATION,
            services.register_for_event,
            self.s2,
            full_event,
        )

    def test_registering_after_cancel_is_allowed_and_keeps_history(self):
        services.register_for_event(self.s1, self.event)
        services.cancel_registration(self.s1, self.event)

        registration = services.register_for_event(self.s1, self.event)

        self.assertEqual(registration.status, Registration.Status.CONFIRMED)
        rows = Registration.objects.filter(event=self.event, student=self.s1)
        self.assertEqual(rows.count(), 2)
        self.assertEqual(
            set(rows.values_list("status", flat=True)),
            {Registration.Status.CANCELLED, Registration.Status.CONFIRMED},
        )
        self.assert_count_matches()

    def test_a_student_can_join_two_different_events(self):
        other_event = make_event(organizer=self.organizer, title="رویداد دوم")
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s1, other_event)
        self.assertEqual(self.s1.registrations.count(), 2)

    def test_organizer_cannot_register(self):
        self.assert_rejected(
            services.NOT_STUDENT,
            services.register_for_event,
            self.organizer,
            self.event,
        )
        self.assertEqual(Registration.objects.filter(event=self.event).count(), 0)
        self.event.refresh_from_db()
        self.assertEqual(self.event.confirmed_count, 0)

    def test_admin_cannot_register(self):
        admin = make_test_user("adm", role=User.Role.ADMIN)
        self.assert_rejected(
            services.NOT_STUDENT,
            services.register_for_event,
            admin,
            self.event,
        )
        self.assertEqual(Registration.objects.filter(event=self.event).count(), 0)
        self.event.refresh_from_db()
        self.assertEqual(self.event.confirmed_count, 0)


class RuleR5PastEventTests(ServiceTestBase):
    """R5: after an event starts, registering and cancelling are impossible."""

    def make_started_event(self) -> Event:
        start_at = timezone.now() - timedelta(hours=1)
        return make_event(
            organizer=self.organizer,
            start_at=start_at,
            end_at=start_at + timedelta(hours=2),
        )

    def test_register_after_start_is_rejected(self):
        event = self.make_started_event()
        self.assert_rejected(
            services.EVENT_STARTED,
            services.register_for_event,
            self.s1,
            event,
        )
        self.assertEqual(Registration.objects.filter(event=event).count(), 0)
        event.refresh_from_db()
        self.assertEqual(event.confirmed_count, 0)

    def test_register_at_the_start_time_is_rejected(self):
        start_at = timezone.now() + timedelta(hours=1)
        event = make_event(
            organizer=self.organizer,
            start_at=start_at,
            end_at=start_at + timedelta(hours=2),
        )
        self.assert_rejected(
            services.EVENT_STARTED,
            services.register_for_event,
            self.s1,
            event,
            now=start_at,
        )

    def test_cancel_after_start_is_rejected(self):
        services.register_for_event(self.s1, self.event)
        past = self.event.start_at + timedelta(minutes=1)
        self.assert_rejected(
            services.EVENT_STARTED,
            services.cancel_registration,
            self.s1,
            self.event,
            now=past,
        )
        row = Registration.objects.get(event=self.event, student=self.s1)
        self.assertEqual(row.status, Registration.Status.CONFIRMED)

    def test_register_and_cancel_before_start_are_allowed(self):
        services.register_for_event(self.s1, self.event)
        cancelled = services.cancel_registration(self.s1, self.event)
        self.assertEqual(cancelled.status, Registration.Status.CANCELLED)

    def test_cancel_without_active_registration_is_rejected(self):
        self.assert_rejected(
            services.NO_ACTIVE_REGISTRATION,
            services.cancel_registration,
            self.s1,
            self.event,
        )


class RuleR6CapacityTests(ServiceTestBase):
    """R6: an organizer cannot set capacity below the confirmed count."""

    def test_capacity_below_confirmed_is_rejected(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)
        self.assert_rejected(
            services.CAPACITY_TOO_SMALL,
            services.update_event,
            self.organizer,
            self.event,
            capacity=1,
        )
        self.event.refresh_from_db()
        self.assertEqual(self.event.capacity, 2)

    def test_capacity_equal_to_confirmed_is_allowed(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)
        updated = services.update_event(self.organizer, self.event, capacity=2)
        self.assertEqual(updated.capacity, 2)

    def test_capacity_above_confirmed_is_allowed(self):
        services.register_for_event(self.s1, self.event)
        updated = services.update_event(self.organizer, self.event, capacity=10)
        self.assertEqual(updated.capacity, 10)

    def test_capacity_zero_is_rejected(self):
        self.assert_rejected(
            services.CAPACITY_BELOW_ONE,
            services.update_event,
            self.organizer,
            self.event,
            capacity=0,
        )

    def test_capacity_below_confirmed_is_counted_after_a_cancel(self):
        services.register_for_event(self.s1, self.event)
        services.register_for_event(self.s2, self.event)
        services.cancel_registration(self.s2, self.event)
        updated = services.update_event(self.organizer, self.event, capacity=1)
        self.assertEqual(updated.capacity, 1)

    def test_non_owner_cannot_update(self):
        other = make_test_user("org2", role=User.Role.ORGANIZER)
        self.assert_rejected(
            services.NOT_OWNER,
            services.update_event,
            other,
            self.event,
            title="دیگر",
        )
        self.event.refresh_from_db()
        self.assertNotEqual(self.event.title, "دیگر")

    def test_update_rejects_end_before_start(self):
        self.assert_rejected(
            services.END_BEFORE_START,
            services.update_event,
            self.organizer,
            self.event,
            end_at=self.event.start_at,
        )

    def test_update_keeps_fields_that_are_not_passed(self):
        old_title = self.event.title
        updated = services.update_event(self.organizer, self.event, location="سالن ۲")
        self.assertEqual(updated.location, "سالن ۲")
        self.assertEqual(updated.title, old_title)
        self.assertEqual(updated.capacity, 2)

    def test_create_event_saves_and_rejects_a_bad_schedule(self):
        start_at = timezone.now() + timedelta(days=5)
        created = services.create_event(
            self.organizer,
            title="همایش",
            start_at=start_at,
            end_at=start_at + timedelta(hours=3),
            location="تالار",
            capacity=40,
        )
        self.assertEqual(created.organizer, self.organizer)
        self.assertEqual(created.status, Event.Status.PUBLISHED)

        self.assert_rejected(
            services.END_BEFORE_START,
            services.create_event,
            self.organizer,
            title="همایش",
            start_at=start_at,
            end_at=start_at,
            location="تالار",
            capacity=40,
        )
        self.assert_rejected(
            services.CAPACITY_BELOW_ONE,
            services.create_event,
            self.organizer,
            title="همایش",
            start_at=start_at,
            end_at=start_at + timedelta(hours=3),
            location="تالار",
            capacity=0,
        )


class RuleR7CancelledEventTests(ServiceTestBase):
    """R7: a cancelled event leaves the public list but stays in students'
    My Events, labelled Cancelled."""

    def test_cancelled_event_leaves_the_public_list(self):
        self.assertIn(self.event, services.public_events())
        services.cancel_event(self.organizer, self.event)
        self.assertNotIn(self.event, services.public_events())

    def test_cancelled_event_stays_in_students_events(self):
        services.register_for_event(self.s1, self.event)
        services.cancel_event(self.organizer, self.event)

        rows = list(services.student_events(self.s1))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].event, self.event)
        self.assertEqual(rows[0].event.status, Event.Status.CANCELLED)
        self.assertEqual(rows[0].event.get_status_display(), "لغوشده")

    def test_my_events_hides_a_row_the_student_cancelled(self):
        services.register_for_event(self.s1, self.event)
        services.cancel_registration(self.s1, self.event)
        self.assertEqual(list(services.student_events(self.s1)), [])

    def test_only_the_owner_can_cancel_the_event(self):
        other = make_test_user("org2", role=User.Role.ORGANIZER)
        self.assert_rejected(
            services.NOT_OWNER,
            services.cancel_event,
            other,
            self.event,
        )
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Event.Status.PUBLISHED)

    def test_event_cannot_be_cancelled_after_start(self):
        past = self.event.start_at + timedelta(minutes=1)
        self.assert_rejected(
            services.EVENT_STARTED,
            services.cancel_event,
            self.organizer,
            self.event,
            now=past,
        )
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Event.Status.PUBLISHED)

    def test_cancelling_twice_is_rejected(self):
        services.cancel_event(self.organizer, self.event)
        self.assert_rejected(
            services.ALREADY_CANCELLED,
            services.cancel_event,
            self.organizer,
            self.event,
        )

    def test_registering_for_a_cancelled_event_is_rejected(self):
        services.cancel_event(self.organizer, self.event)
        self.assert_rejected(
            services.EVENT_CANCELLED,
            services.register_for_event,
            self.s1,
            self.event,
        )
        self.assertEqual(Registration.objects.filter(event=self.event).count(), 0)

    def test_cancelling_a_registration_for_a_cancelled_event_is_rejected(self):
        services.register_for_event(self.s1, self.event)
        services.cancel_event(self.organizer, self.event)
        self.assert_rejected(
            services.EVENT_CANCELLED,
            services.cancel_registration,
            self.s1,
            self.event,
        )
        row = Registration.objects.get(event=self.event, student=self.s1)
        self.assertEqual(row.status, Registration.Status.CONFIRMED)

    def test_cancelled_event_keeps_its_registrations(self):
        services.register_for_event(self.s1, self.event)
        services.cancel_event(self.organizer, self.event)
        self.assertEqual(self.event.registrations.count(), 1)
        self.assert_count_matches()


class SeatStateTests(ServiceTestBase):
    def test_seat_state_for_a_new_student(self):
        state = services.event_seat_state(self.event, self.s1)
        self.assertEqual(state.capacity, 2)
        self.assertEqual(state.confirmed, 0)
        self.assertEqual(state.remaining, 2)
        self.assertFalse(state.is_full)
        self.assertTrue(state.is_open)
        self.assertIsNone(state.registration_status)
        self.assertTrue(state.can_register)
        self.assertFalse(state.can_cancel)

    def test_seat_state_for_a_confirmed_student(self):
        services.register_for_event(self.s1, self.event)
        state = services.event_seat_state(self.event, self.s1)
        self.assertEqual(state.registration_status, Registration.Status.CONFIRMED)
        self.assertEqual(state.remaining, 1)
        self.assertFalse(state.can_register)
        self.assertTrue(state.can_cancel)

    def test_seat_state_for_a_waitlisted_student(self):
        full_event = make_event(organizer=self.organizer, capacity=1)
        services.register_for_event(self.s1, full_event)
        services.register_for_event(self.s2, full_event)
        state = services.event_seat_state(full_event, self.s2)
        self.assertTrue(state.is_full)
        self.assertEqual(state.remaining, 0)
        self.assertEqual(state.registration_status, Registration.Status.WAITLISTED)
        self.assertEqual(state.waiting_position, 1)
        self.assertTrue(state.can_cancel)

    def test_seat_state_for_a_started_event(self):
        start_at = timezone.now() - timedelta(hours=1)
        started = make_event(
            organizer=self.organizer,
            start_at=start_at,
            end_at=start_at + timedelta(hours=2),
        )
        state = services.event_seat_state(started, self.s1)
        self.assertFalse(state.is_open)
        self.assertFalse(state.can_register)
        self.assertFalse(state.can_cancel)

    def test_seat_state_disallows_cancellation_for_started_confirmed_registration(self):
        services.register_for_event(self.s1, self.event)
        start_at = timezone.now() - timedelta(hours=1)
        Event.objects.filter(pk=self.event.pk).update(
            start_at=start_at,
            end_at=start_at + timedelta(hours=2),
        )

        state = services.event_seat_state(self.event, self.s1)

        self.assertEqual(state.registration_status, Registration.Status.CONFIRMED)
        self.assertFalse(state.is_open)
        self.assertFalse(state.can_cancel)
        self.assertFalse(state.can_register)
