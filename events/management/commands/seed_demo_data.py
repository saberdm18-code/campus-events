"""Management command that creates demo accounts and sample data.

The command is manual and idempotent. It never overwrites an existing
user's password or changes an existing user's role, so real users are safe.
"""

from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from events import services
from events.models import Event, Registration


DEMO_STUDENT_USERNAME = "demo_student"
DEMO_ORGANIZER_USERNAME = "demo_organizer"
DEMO_ADMIN_USERNAME = "demo_admin"
DEMO_PASSWORD = "DemoPass123!"
SAMPLE_STUDENT_USERNAME = "sample_student"

EVENT_SPECS = [
    {
        "title": "کارگاه برنامه‌نویسی پایتون",
        "description": "کارگاه عملی آشنایی با پایتون و Django برای دانشجویان.",
        "category": Event.Category.WORKSHOP,
        "days": 7,
        "capacity": 3,
        "location": "سالن کارگاه ۱",
    },
    {
        "title": "سمینار هوش مصنوعی",
        "description": "سمینار معرفی کاربردهای هوش مصنوعی در آموزش.",
        "category": Event.Category.SEMINAR,
        "days": 10,
        "capacity": 1,
        "location": "سالن اصلی",
    },
    {
        "title": "مسابقه الگوریتم",
        "description": "مسابقهٔ برنامه‌نویسی الگوریتمی برای تیم‌های دانشجویی.",
        "category": Event.Category.COMPETITION,
        "days": 14,
        "capacity": 20,
        "location": "آزمایشگاه کامپیوتر",
    },
    {
        "title": "بازدید از شرکت فناوری",
        "description": "بازدید آموزشی از یک شرکت فناوری محلی.",
        "category": Event.Category.TRIP,
        "days": 21,
        "capacity": 15,
        "location": "دروازهٔ اصلی دانشگاه",
    },
    {
        "title": "سمینار لغو شدهٔ نمونه",
        "description": "رویدادی که برای نمایش وضعیت لغو‌شده ایجاد شده است.",
        "category": Event.Category.SEMINAR,
        "days": 5,
        "capacity": 10,
        "location": "سالن کوچک",
    },
]


class Command(BaseCommand):
    help = "Create demo accounts and sample events for testing the application."

    def handle(self, *args, **options):
        with transaction.atomic():
            student = self._get_or_create_user(
                DEMO_STUDENT_USERNAME, User.Role.STUDENT
            )
            organizer = self._get_or_create_user(
                DEMO_ORGANIZER_USERNAME, User.Role.ORGANIZER
            )
            admin_user = self._get_or_create_admin(DEMO_ADMIN_USERNAME)
            sample_student = self._get_or_create_user(
                SAMPLE_STUDENT_USERNAME, User.Role.STUDENT
            )

            events = self._seed_events(organizer)
            self._seed_registrations(student, sample_student, events)

        self.stdout.write(self.style.SUCCESS("Demo data is ready."))
        self.stdout.write(f"Student:   {DEMO_STUDENT_USERNAME} / {DEMO_PASSWORD}")
        self.stdout.write(f"Organizer: {DEMO_ORGANIZER_USERNAME} / {DEMO_PASSWORD}")
        self.stdout.write(f"Admin:     {DEMO_ADMIN_USERNAME} / {DEMO_PASSWORD}")

    def _get_or_create_user(self, username: str, role: str) -> User:
        user = User.objects.filter(username=username).first()
        if user is not None:
            return user
        return User.objects.create_user(
            username=username,
            password=DEMO_PASSWORD,
            role=role,
        )

    def _get_or_create_admin(self, username: str) -> User:
        user = User.objects.filter(username=username).first()
        if user is not None:
            return user
        return User.objects.create_superuser(
            username=username,
            password=DEMO_PASSWORD,
        )

    def _seed_events(self, organizer: User) -> dict[str, Event]:
        now = timezone.now()
        events: dict[str, Event] = {}
        for spec in EVENT_SPECS:
            start_at = now + timedelta(days=spec["days"])
            end_at = start_at + timedelta(hours=2)
            event, _created = Event.objects.get_or_create(
                organizer=organizer,
                title=spec["title"],
                defaults={
                    "description": spec["description"],
                    "category": spec["category"],
                    "start_at": start_at,
                    "end_at": end_at,
                    "location": spec["location"],
                    "capacity": spec["capacity"],
                },
            )
            events[spec["title"]] = event
        return events

    def _seed_registrations(
        self, student: User, sample_student: User, events: dict[str, Event]
    ) -> None:
        workshop = events["کارگاه برنامه‌نویسی پایتون"]
        seminar = events["سمینار هوش مصنوعی"]
        competition = events["مسابقه الگوریتم"]
        cancelled_title = "سمینار لغو شدهٔ نمونه"
        cancelled_event = events[cancelled_title]

        self._register_if_absent(student, workshop)
        # Fill the single-seat seminar so the demo student lands on the waitlist.
        self._register_if_absent(sample_student, seminar)
        self._register_if_absent(student, seminar)
        self._register_if_absent(student, competition)

        # Cancelled event example (R7): register, then cancel the event.
        if cancelled_event.status == Event.Status.PUBLISHED:
            self._register_if_absent(student, cancelled_event)
            try:
                services.cancel_event(
                    cancelled_event.organizer, cancelled_event
                )
            except Exception:  # noqa: BLE001 - idempotent best effort
                pass

    def _register_if_absent(self, student: User, event: Event) -> None:
        if Registration.objects.filter(
            event=event, student=student, status__in=Registration.ACTIVE_STATUSES
        ).exists():
            return
        try:
            services.register_for_event(student, event)
        except Exception:  # noqa: BLE001 - skip if a rule prevents it
            pass