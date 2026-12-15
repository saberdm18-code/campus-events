"""Concurrency tests for the service layer.

SQLite has no row locks, so correctness comes from one conditional UPDATE
per decision. These tests start real threads on the test database and check
the result after all threads finish.

SQLite allows only one writer at a time. When two threads write at the same
moment, one of them can get "database is locked". That is a database lock,
not a broken rule: the transaction rolls back and the caller can retry.
`run_concurrently` retries a locked call a few times and reports how many
retries were needed. A test fails if any call still ends with an error.
"""

import threading
import time
from collections import Counter
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import OperationalError, connections
from django.test import TransactionTestCase
from django.utils import timezone

from accounts.models import User
from events import services
from events.models import Event, Registration

MAX_ATTEMPTS = 25
RETRY_PAUSE = 0.05


def make_user(username: str, role: str = User.Role.STUDENT) -> User:
    return User.objects.create(username=username, role=role)


def make_event(organizer: User, capacity: int) -> Event:
    start_at = timezone.now() + timedelta(days=7)
    return Event.objects.create(
        title="رویداد هم‌زمانی",
        description="",
        category=Event.Category.SEMINAR,
        start_at=start_at,
        end_at=start_at + timedelta(hours=2),
        location="سالن",
        capacity=capacity,
        organizer=organizer,
    )


class ConcurrencyTestBase(TransactionTestCase):
    """Base class with a helper that runs callables in parallel threads."""

    def run_concurrently(self, *functions):
        """Run functions at the same time and return their outcomes.

        Each outcome is ("ok", value) or ("error", exception).
        """
        outcomes: list[tuple[str, object]] = [("error", None)] * len(functions)
        attempts_used = [0] * len(functions)
        barrier = threading.Barrier(len(functions))

        def worker(index: int, func) -> None:
            try:
                barrier.wait(timeout=10)
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    attempts_used[index] = attempt
                    try:
                        outcomes[index] = ("ok", func())
                        return
                    except OperationalError as exc:
                        if "locked" not in str(exc).lower() or attempt == MAX_ATTEMPTS:
                            outcomes[index] = ("error", exc)
                            return
                        time.sleep(RETRY_PAUSE)
            except Exception as exc:  # a barrier error must not hang the test
                outcomes[index] = ("error", exc)
            finally:
                connections.close_all()

        threads = [
            threading.Thread(target=worker, args=(index, func), daemon=True)
            for index, func in enumerate(functions)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)

        self.assertFalse(
            any(thread.is_alive() for thread in threads),
            "a worker thread did not finish",
        )
        self.retries_needed.extend(attempt - 1 for attempt in attempts_used)
        return outcomes

    def setUp(self):
        self.retries_needed: list[int] = []

    def assert_clean_outcome(self, outcome):
        kind, value = outcome
        self.assertEqual(kind, "ok", f"unexpected error: {value!r}")
        return value

    def assert_count_matches(self, event: Event) -> int:
        event.refresh_from_db()
        real = Registration.objects.filter(
            event=event, status=Registration.Status.CONFIRMED
        ).count()
        self.assertEqual(event.confirmed_count, real)
        self.assertLessEqual(real, event.capacity)
        return real


class RegisterConcurrencyTests(ConcurrencyTestBase):
    def setUp(self):
        super().setUp()
        self.organizer = make_user("org", role=User.Role.ORGANIZER)

    def test_five_students_register_at_once_for_one_seat(self):
        event = make_event(self.organizer, capacity=1)
        students = [make_user(f"c{i}") for i in range(5)]

        outcomes = self.run_concurrently(
            *[lambda s=s: services.register_for_event(s, event) for s in students]
        )

        for outcome in outcomes:
            self.assert_clean_outcome(outcome)
        self.assertEqual(self.assert_count_matches(event), 1)
        self.assertEqual(
            Registration.objects.filter(
                event=event, status=Registration.Status.CONFIRMED
            ).count(),
            1,
        )
        self.assertEqual(
            Registration.objects.filter(
                event=event, status=Registration.Status.WAITLISTED
            ).count(),
            4,
        )

    def test_same_student_registers_twice_at_once(self):
        event = make_event(self.organizer, capacity=2)
        student = make_user("dup")

        outcomes = self.run_concurrently(
            lambda: services.register_for_event(student, event),
            lambda: services.register_for_event(student, event),
        )

        kinds = Counter(kind for kind, _ in outcomes)
        self.assertEqual(kinds["ok"], 1, outcomes)
        self.assertEqual(kinds["error"], 1, outcomes)
        error = next(value for kind, value in outcomes if kind == "error")
        self.assertIsInstance(error, ValidationError)
        active = Registration.objects.filter(
            event=event,
            student=student,
            status__in=Registration.Status.values,
        ).exclude(status=Registration.Status.CANCELLED)
        self.assertEqual(active.count(), 1)
        self.assertEqual(self.assert_count_matches(event), 1)

    def test_register_and_lower_capacity_at_the_same_time(self):
        event = make_event(self.organizer, capacity=5)
        for index in range(4):
            services.register_for_event(make_user(f"base{index}"), event)
        newcomer = make_user("newcomer")

        outcomes = self.run_concurrently(
            lambda: services.register_for_event(newcomer, event),
            lambda: services.update_event(self.organizer, event, capacity=4),
        )

        self.assert_clean_outcome(outcomes[0])
        event.refresh_from_db()
        confirmed = self.assert_count_matches(event)

        update_kind, update_value = outcomes[1]
        if update_kind == "ok":
            # The update won: capacity is 4 and the newcomer is on the list.
            self.assertEqual(event.capacity, 4)
            self.assertEqual(confirmed, 4)
            row = Registration.objects.get(event=event, student=newcomer)
            self.assertEqual(row.status, Registration.Status.WAITLISTED)
        else:
            # The newcomer took the fifth seat first, so R6 rejected the update.
            self.assertIsInstance(update_value, ValidationError)
            self.assertEqual(update_value.messages, [services.CAPACITY_TOO_SMALL])
            self.assertEqual(event.capacity, 5)
            self.assertEqual(confirmed, 5)
            row = Registration.objects.get(event=event, student=newcomer)
            self.assertEqual(row.status, Registration.Status.CONFIRMED)


class CancelConcurrencyTests(ConcurrencyTestBase):
    def setUp(self):
        super().setUp()
        self.organizer = make_user("org", role=User.Role.ORGANIZER)
        self.event = make_event(self.organizer, capacity=2)
        self.s1 = make_user("s1")
        self.s2 = make_user("s2")
        self.s3 = make_user("s3")
        self.s4 = make_user("s4")
        for student in (self.s1, self.s2, self.s3, self.s4):
            services.register_for_event(student, self.event)

    def test_two_cancels_promote_the_two_waiting_students(self):
        outcomes = self.run_concurrently(
            lambda: services.cancel_registration(self.s1, self.event),
            lambda: services.cancel_registration(self.s2, self.event),
        )

        for outcome in outcomes:
            self.assert_clean_outcome(outcome)
        self.assertEqual(self.assert_count_matches(self.event), 2)
        self.assertEqual(
            Registration.objects.get(event=self.event, student=self.s3).status,
            Registration.Status.CONFIRMED,
        )
        self.assertEqual(
            Registration.objects.get(event=self.event, student=self.s4).status,
            Registration.Status.CONFIRMED,
        )
        self.assertEqual(
            Registration.objects.filter(
                event=self.event, status=Registration.Status.WAITLISTED
            ).count(),
            0,
        )

    def test_same_student_cancels_twice_at_once(self):
        event = make_event(self.organizer, capacity=1)
        student = make_user("once")
        services.register_for_event(student, event)

        outcomes = self.run_concurrently(
            lambda: services.cancel_registration(student, event),
            lambda: services.cancel_registration(student, event),
        )

        kinds = Counter(kind for kind, _ in outcomes)
        self.assertEqual(kinds["ok"], 1, outcomes)
        self.assertEqual(kinds["error"], 1, outcomes)
        error = next(value for kind, value in outcomes if kind == "error")
        self.assertIsInstance(error, ValidationError)
        self.assertEqual(self.assert_count_matches(event), 0)
        self.assertEqual(event.registrations.count(), 1)
        self.assertEqual(
            event.registrations.get().status, Registration.Status.CANCELLED
        )

    def test_cancel_and_new_registration_at_the_same_time(self):
        event = make_event(self.organizer, capacity=1)
        holder = make_user("holder")
        newcomer = make_user("newcomer")
        services.register_for_event(holder, event)

        outcomes = self.run_concurrently(
            lambda: services.cancel_registration(holder, event),
            lambda: services.register_for_event(newcomer, event),
        )

        for outcome in outcomes:
            self.assert_clean_outcome(outcome)
        confirmed = self.assert_count_matches(event)
        self.assertEqual(confirmed, 1)
        self.assertEqual(
            Registration.objects.filter(
                event=event, status=Registration.Status.WAITLISTED
            ).count(),
            0,
        )
        row = Registration.objects.get(event=event, student=newcomer)
        self.assertEqual(row.status, Registration.Status.CONFIRMED)
        self.assertEqual(
            Registration.objects.get(event=event, student=holder).status,
            Registration.Status.CANCELLED,
        )
