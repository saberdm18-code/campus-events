"""Tests for organizer event management."""

from datetime import timedelta

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.test import RequestFactory
from jalali_suite.utils import to_jalali, to_jalali_datetime, format_jalali, normalize_digits
from jalali_suite.forms import SplitJalaliDateTimeField
from accounts.models import User
from events.admin import EventAdmin
from django.contrib.admin.sites import AdminSite
from events.forms import EventForm
from events.models import Event, Registration
from events import services


def make_organizer(username):
    return User.objects.create_user(
        username=username,
        password="StrongPass123!",
        role=User.Role.ORGANIZER,
    )


def make_student(username):
    return User.objects.create_user(username=username, password="StrongPass123!")


def event_payload(start_offset_days=7, capacity=10, title="رویداد تست", as_form=False):
    start_at = timezone.now() + timedelta(days=start_offset_days)
    end_at = start_at + timedelta(hours=2)
    data = {
        "title": title,
        "description": "توضیحات",
        "category": Event.Category.SEMINAR,
        "start_at": start_at,
        "end_at": end_at,
        "location": "سالن",
        "capacity": capacity,
    }
    if as_form:
        start_jalali = to_jalali(start_at)
        end_jalali = to_jalali(end_at)
        data["start_at_0"] = start_jalali.strftime("%Y-%m-%d")
        data["start_at_1"] = timezone.localtime(start_at).strftime("%H:%M")
        data["end_at_0"] = end_jalali.strftime("%Y-%m-%d")
        data["end_at_1"] = timezone.localtime(end_at).strftime("%H:%M")
        del data["start_at"]
        del data["end_at"]
    return data


class AdminRegistrationTests(TestCase):
    def test_event_and_registration_models_are_registered(self):
        self.assertTrue(admin.site.is_registered(Event))
        self.assertTrue(admin.site.is_registered(Registration))

    def test_user_model_is_registered(self):
        self.assertTrue(admin.site.is_registered(User))

    def test_admin_index_requires_staff(self):
        admin_user = User.objects.create_superuser(
            username="siteadmin", password="StrongPass123!"
        )
        student = make_student("student")

        self.client.login(username="siteadmin", password="StrongPass123!")
        self.assertEqual(self.client.get("/admin/").status_code, 200)

        self.client.logout()
        self.client.login(username="student", password="StrongPass123!")
        response = self.client.get("/admin/")
        self.assertNotEqual(response.status_code, 200)


class OrganizerPermissionTests(TestCase):
    def test_anonymous_user_is_redirected_from_dashboard(self):
        response = self.client.get(reverse("events:dashboard"))
        self.assertEqual(response.status_code, 302)

    def test_student_cannot_access_dashboard(self):
        student = make_student("student")
        self.client.login(username="student", password="StrongPass123!")
        self.assertEqual(self.client.get(reverse("events:dashboard")).status_code, 403)

    def test_student_cannot_create_event(self):
        student = make_student("student")
        self.client.login(username="student", password="StrongPass123!")
        response = self.client.post(reverse("events:create_event"), event_payload())
        self.assertEqual(response.status_code, 403)


class OrganizerEventManagementTests(TestCase):
    def setUp(self):
        self.organizer = make_organizer("organizer")
        self.other_organizer = make_organizer("other")
        self.client.login(username="organizer", password="StrongPass123!")

    def test_dashboard_shows_only_own_events(self):
        own_event = services.create_event(self.organizer, **event_payload(title="رویداد من"))
        services.create_event(self.other_organizer, **event_payload(title="رویداد دیگری"))

        response = self.client.get(reverse("events:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "رویداد من")
        self.assertNotContains(response, "رویداد دیگری")
        self.assertEqual(list(response.context["events"]), [own_event])

    def test_organizer_can_create_event(self):
        response = self.client.post(reverse("events:create_event"), event_payload(as_form=True))
        self.assertRedirects(response, reverse("events:dashboard"))
        event = Event.objects.get(title="رویداد تست")
        self.assertEqual(event.organizer, self.organizer)

    def test_create_event_rejects_bad_schedule(self):
        payload = event_payload(as_form=True)
        payload["end_at_0"] = payload["start_at_0"]
        payload["end_at_1"] = payload["start_at_1"]
        response = self.client.post(reverse("events:create_event"), payload)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertFalse(Event.objects.filter(title="رویداد تست").exists())

    def test_organizer_can_edit_own_event(self):
        event = services.create_event(self.organizer, **event_payload())
        payload = event_payload(title="عنوان جدید", as_form=True)
        payload["capacity"] = 20

        response = self.client.post(
            reverse("events:edit_event", args=[event.pk]), payload
        )
        self.assertRedirects(response, reverse("events:dashboard"))
        event.refresh_from_db()
        self.assertEqual(event.title, "عنوان جدید")
        self.assertEqual(event.capacity, 20)

    def test_non_owner_cannot_edit_event(self):
        event = services.create_event(self.other_organizer, **event_payload())
        response = self.client.post(
            reverse("events:edit_event", args=[event.pk]), event_payload(as_form=True)
        )
        self.assertEqual(response.status_code, 403)

    def test_edit_rejects_capacity_below_confirmed_count(self):
        event = services.create_event(self.organizer, **event_payload(capacity=2))
        student_one = make_student("s1")
        student_two = make_student("s2")
        services.register_for_event(student_one, event)
        services.register_for_event(student_two, event)

        payload = event_payload(capacity=1, as_form=True)
        response = self.client.post(
            reverse("events:edit_event", args=[event.pk]), payload
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        event.refresh_from_db()
        self.assertEqual(event.capacity, 2)

    def test_organizer_can_cancel_own_event(self):
        event = services.create_event(self.organizer, **event_payload())
        response = self.client.post(reverse("events:cancel_event", args=[event.pk]))
        self.assertRedirects(response, reverse("events:dashboard"))
        event.refresh_from_db()
        self.assertEqual(event.status, Event.Status.CANCELLED)

    def test_cannot_cancel_started_event(self):
        event = services.create_event(self.organizer, **event_payload())
        started_at = timezone.now() - timedelta(days=1)
        Event.objects.filter(pk=event.pk).update(
            start_at=started_at, end_at=started_at + timedelta(hours=2)
        )
        response = self.client.post(reverse("events:cancel_event", args=[event.pk]))
        self.assertEqual(response.status_code, 302)
        event.refresh_from_db()
        self.assertEqual(event.status, Event.Status.PUBLISHED)

    def test_non_owner_cannot_cancel_event(self):
        event = services.create_event(self.other_organizer, **event_payload())
        response = self.client.post(reverse("events:cancel_event", args=[event.pk]))
        self.assertEqual(response.status_code, 403)

    def test_participants_page_shows_registrations(self):
        event = services.create_event(self.organizer, **event_payload(capacity=1))
        first_student = make_student("first")
        second_student = make_student("second")
        services.register_for_event(first_student, event)
        services.register_for_event(second_student, event)

        response = self.client.get(reverse("events:participants", args=[event.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "first")
        self.assertContains(response, "second")
        self.assertEqual(response.context["registrations"].count(), 2)

    def test_non_owner_cannot_view_participants(self):
        event = services.create_event(self.other_organizer, **event_payload())
        response = self.client.get(reverse("events:participants", args=[event.pk]))
        self.assertEqual(response.status_code, 403)


class PublicEventPagesTests(TestCase):
    def setUp(self):
        self.organizer = make_organizer("organizer")
        self.published_event = services.create_event(
            self.organizer,
            title="سمینار هوش مصنوعی",
            description="توضیحات سمینار",
            category=Event.Category.SEMINAR,
            start_at=timezone.now() + timedelta(days=7),
            end_at=timezone.now() + timedelta(days=7, hours=2),
            location="سالن اصلی",
            capacity=5,
        )
        self.cancelled_event = services.create_event(
            self.organizer,
            title="کارگاه لغو شده",
            description="توضیحات کارگاه",
            category=Event.Category.WORKSHOP,
            start_at=timezone.now() + timedelta(days=8),
            end_at=timezone.now() + timedelta(days=8, hours=2),
            location="سالن کوچک",
            capacity=3,
        )
        services.cancel_event(self.organizer, self.cancelled_event)

    def test_public_list_shows_only_published_events(self):
        response = self.client.get(reverse("events:event_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "سمینار هوش مصنوعی")
        self.assertNotContains(response, "کارگاه لغو شده")

    def test_search_filters_events_by_title(self):
        response = self.client.get(reverse("events:event_list"), {"q": "هوش مصنوعی"})
        self.assertContains(response, "سمینار هوش مصنوعی")
        self.assertNotContains(response, "کارگاه لغو شده")

    def test_category_filter_filters_events(self):
        services.create_event(
            self.organizer,
            title="مسابقه برنامه‌نویسی",
            description="توضیحات مسابقه",
            category=Event.Category.COMPETITION,
            start_at=timezone.now() + timedelta(days=9),
            end_at=timezone.now() + timedelta(days=9, hours=2),
            location="آزمایشگاه",
            capacity=4,
        )
        response = self.client.get(
            reverse("events:event_list"), {"category": Event.Category.COMPETITION}
        )
        self.assertContains(response, "مسابقه برنامه‌نویسی")
        self.assertNotContains(response, "سمینار هوش مصنوعی")

    def test_detail_page_shows_remaining_capacity(self):
        student = make_student("student")
        services.register_for_event(student, self.published_event)
        services.register_for_event(make_student("student2"), self.published_event)

        response = self.client.get(
            reverse("events:event_detail", args=[self.published_event.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["seat_state"].remaining, 3)
        self.assertContains(response, "سمینار هوش مصنوعی")

    def test_cancelled_event_detail_is_not_public(self):
        response = self.client.get(
            reverse("events:event_detail", args=[self.cancelled_event.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_anonymous_user_can_view_public_event_detail(self):
        response = self.client.get(
            reverse("events:event_detail", args=[self.published_event.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "برای ثبت‌نام وارد شوید")

    def test_future_open_event_shows_registration_action_not_started_message(self):
        make_student("future_student")
        self.client.login(username="future_student", password="StrongPass123!")

        response = self.client.get(
            reverse("events:event_detail", args=[self.published_event.pk])
        )

        register_url = reverse("events:register_event", args=[self.published_event.pk])
        self.assertTrue(response.context["seat_state"].is_open)
        self.assertContains(response, f'action="{register_url}"')
        self.assertNotContains(response, "زمان برگزاری رویداد فرا رسیده است.")
        self.assertNotContains(response, "امکان ثبت‌نام در این رویداد وجود ندارد.")

    def test_started_event_shows_started_message_without_registration_action(self):
        make_student("started_student")
        start_at = timezone.now() - timedelta(hours=1)
        Event.objects.filter(pk=self.published_event.pk).update(
            start_at=start_at,
            end_at=start_at + timedelta(hours=2),
        )
        self.client.login(username="started_student", password="StrongPass123!")

        response = self.client.get(
            reverse("events:event_detail", args=[self.published_event.pk])
        )

        register_url = reverse("events:register_event", args=[self.published_event.pk])
        self.assertContains(response, "زمان برگزاری رویداد فرا رسیده است.")
        self.assertNotContains(response, f'action="{register_url}"')


class StudentRegistrationTests(TestCase):
    def setUp(self):
        self.organizer = make_organizer("organizer")
        self.student = make_student("student")
        self.other_student = make_student("other")
        self.event = services.create_event(
            self.organizer,
            title="رویداد ثبت‌نام",
            description="توضیحات",
            category=Event.Category.SEMINAR,
            start_at=timezone.now() + timedelta(days=7),
            end_at=timezone.now() + timedelta(days=7, hours=2),
            location="سالن",
            capacity=2,
        )

    def test_anonymous_user_is_redirected_to_login_for_registration(self):
        response = self.client.post(
            reverse("events:register_event", args=[self.event.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)

    def test_non_student_cannot_register(self):
        organizer = make_organizer("organizer2")
        self.client.login(username="organizer2", password="StrongPass123!")
        response = self.client.post(
            reverse("events:register_event", args=[self.event.pk])
        )
        self.assertEqual(response.status_code, 403)

    def test_student_can_register_for_published_event(self):
        self.client.login(username="student", password="StrongPass123!")
        response = self.client.post(
            reverse("events:register_event", args=[self.event.pk])
        )
        self.assertRedirects(response, reverse("events:event_detail", args=[self.event.pk]))
        registration = Registration.objects.get(event=self.event, student=self.student)
        self.assertEqual(registration.status, Registration.Status.CONFIRMED)
        self.event.refresh_from_db()
        self.assertEqual(self.event.confirmed_count, 1)

    def test_duplicate_registration_is_rejected(self):
        services.register_for_event(self.student, self.event)
        self.client.login(username="student", password="StrongPass123!")
        response = self.client.post(
            reverse("events:register_event", args=[self.event.pk])
        )
        self.assertRedirects(response, reverse("events:event_detail", args=[self.event.pk]))
        self.assertEqual(
            Registration.objects.filter(event=self.event, student=self.student).count(), 1
        )
        self.event.refresh_from_db()
        self.assertEqual(self.event.confirmed_count, 1)

    def test_full_event_places_student_on_waitlist(self):
        services.register_for_event(self.student, self.event)
        services.register_for_event(self.other_student, self.event)
        third_student = make_student("third")
        self.client.login(username="third", password="StrongPass123!")
        response = self.client.post(
            reverse("events:register_event", args=[self.event.pk])
        )
        self.assertRedirects(response, reverse("events:event_detail", args=[self.event.pk]))
        registration = Registration.objects.get(event=self.event, student=third_student)
        self.assertEqual(registration.status, Registration.Status.WAITLISTED)
        detail = self.client.get(reverse("events:event_detail", args=[self.event.pk]))
        self.assertEqual(detail.context["seat_state"].waiting_position, 1)

    def test_cancel_promotes_first_waitlisted_student(self):
        full_event = services.create_event(
            self.organizer,
            title="رویداد پُر",
            description="توضیحات",
            category=Event.Category.SEMINAR,
            start_at=timezone.now() + timedelta(days=7),
            end_at=timezone.now() + timedelta(days=7, hours=2),
            location="سالن",
            capacity=1,
        )
        services.register_for_event(self.student, full_event)
        services.register_for_event(self.other_student, full_event)

        self.client.login(username="student", password="StrongPass123!")
        response = self.client.post(
            reverse("events:cancel_registration", args=[full_event.pk])
        )
        self.assertRedirects(response, reverse("events:event_detail", args=[full_event.pk]))

        cancelled = Registration.objects.get(event=full_event, student=self.student)
        promoted = Registration.objects.get(event=full_event, student=self.other_student)
        self.assertEqual(cancelled.status, Registration.Status.CANCELLED)
        self.assertEqual(promoted.status, Registration.Status.CONFIRMED)
        full_event.refresh_from_db()
        self.assertEqual(full_event.confirmed_count, 1)

    def test_cancel_without_active_registration_redirects(self):
        self.client.login(username="student", password="StrongPass123!")
        response = self.client.post(
            reverse("events:cancel_registration", args=[self.event.pk])
        )
        self.assertRedirects(response, reverse("events:event_detail", args=[self.event.pk]))
        self.event.refresh_from_db()
        self.assertEqual(self.event.confirmed_count, 0)

    def test_cannot_cancel_started_event(self):
        future_event = services.create_event(
            self.organizer,
            title="رویداد آینده",
            description="توضیحات",
            category=Event.Category.SEMINAR,
            start_at=timezone.now() + timedelta(days=7),
            end_at=timezone.now() + timedelta(days=7, hours=2),
            location="سالن",
            capacity=2,
        )
        services.register_for_event(self.student, future_event)
        past_start = timezone.now() - timedelta(days=1)
        Event.objects.filter(pk=future_event.pk).update(
            start_at=past_start, end_at=past_start + timedelta(hours=2)
        )
        self.client.login(username="student", password="StrongPass123!")
        response = self.client.post(
            reverse("events:cancel_registration", args=[future_event.pk])
        )
        self.assertRedirects(response, reverse("events:event_detail", args=[future_event.pk]))
        registration = Registration.objects.get(event=future_event, student=self.student)
        self.assertEqual(registration.status, Registration.Status.CONFIRMED)

    def test_anonymous_user_is_redirected_to_login_for_cancellation(self):
        response = self.client.post(
            reverse("events:cancel_registration", args=[self.event.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)

    def test_non_student_cannot_cancel_registration(self):
        organizer = make_organizer("organizer2")
        self.client.login(username="organizer2", password="StrongPass123!")
        response = self.client.post(
            reverse("events:cancel_registration", args=[self.event.pk])
        )
        self.assertEqual(response.status_code, 403)

    def test_future_confirmed_registration_shows_cancel_action(self):
        services.register_for_event(self.student, self.event)
        self.client.login(username="student", password="StrongPass123!")

        response = self.client.get(
            reverse("events:event_detail", args=[self.event.pk])
        )

        cancel_url = reverse("events:cancel_registration", args=[self.event.pk])
        self.assertContains(response, "وضعیت ثبت‌نام: تأییدشده")
        self.assertContains(response, f'action="{cancel_url}"')
        self.assertContains(response, "لغو ثبت‌نام")

    def test_started_event_hides_cancel_action_for_confirmed_registration(self):
        services.register_for_event(self.student, self.event)
        start_at = timezone.now() - timedelta(hours=1)
        Event.objects.filter(pk=self.event.pk).update(
            start_at=start_at,
            end_at=start_at + timedelta(hours=2),
        )
        self.client.login(username="student", password="StrongPass123!")

        response = self.client.get(
            reverse("events:event_detail", args=[self.event.pk])
        )

        cancel_url = reverse("events:cancel_registration", args=[self.event.pk])
        self.assertContains(response, "وضعیت ثبت‌نام: تأییدشده")
        self.assertNotContains(response, f'action="{cancel_url}"')
        self.assertNotContains(response, "لغو ثبت‌نام")

    def test_started_event_hides_cancel_action_for_waitlisted_registration(self):
        full_event = services.create_event(
            self.organizer,
            title="رویداد شروع‌شده پُر",
            description="توضیحات",
            category=Event.Category.SEMINAR,
            start_at=timezone.now() + timedelta(days=7),
            end_at=timezone.now() + timedelta(days=7, hours=2),
            location="سالن",
            capacity=1,
        )
        services.register_for_event(self.student, full_event)
        services.register_for_event(self.other_student, full_event)
        start_at = timezone.now() - timedelta(hours=1)
        Event.objects.filter(pk=full_event.pk).update(
            start_at=start_at,
            end_at=start_at + timedelta(hours=2),
        )
        self.client.login(username="other", password="StrongPass123!")

        response = self.client.get(
            reverse("events:event_detail", args=[full_event.pk])
        )

        cancel_url = reverse("events:cancel_registration", args=[full_event.pk])
        self.assertContains(response, "وضعیت ثبت‌نام: لیست انتظار (موقعیت 1)")
        self.assertNotContains(response, f'action="{cancel_url}"')
        self.assertNotContains(response, "لغو ثبت‌نام")


class MyEventsTests(TestCase):
    def setUp(self):
        self.organizer = make_organizer("organizer")
        self.student = make_student("student")
        self.other_student = make_student("other")

        self.confirmed_event = services.create_event(
            self.organizer,
            title="رویداد تأییدشده",
            description="توضیحات",
            category=Event.Category.SEMINAR,
            start_at=timezone.now() + timedelta(days=7),
            end_at=timezone.now() + timedelta(days=7, hours=2),
            location="سالن",
            capacity=2,
        )
        services.register_for_event(self.student, self.confirmed_event)

        self.waitlisted_event = services.create_event(
            self.organizer,
            title="رویداد انتظار",
            description="توضیحات",
            category=Event.Category.WORKSHOP,
            start_at=timezone.now() + timedelta(days=8),
            end_at=timezone.now() + timedelta(days=8, hours=2),
            location="سالن",
            capacity=1,
        )
        services.register_for_event(self.other_student, self.waitlisted_event)
        services.register_for_event(self.student, self.waitlisted_event)

        self.cancelled_event = services.create_event(
            self.organizer,
            title="رویداد لغو شده",
            description="توضیحات",
            category=Event.Category.SEMINAR,
            start_at=timezone.now() + timedelta(days=9),
            end_at=timezone.now() + timedelta(days=9, hours=2),
            location="سالن",
            capacity=2,
        )
        services.register_for_event(self.student, self.cancelled_event)
        services.cancel_event(self.organizer, self.cancelled_event)

        self.other_event = services.create_event(
            self.organizer,
            title="رویداد دیگران",
            description="توضیحات",
            category=Event.Category.SEMINAR,
            start_at=timezone.now() + timedelta(days=10),
            end_at=timezone.now() + timedelta(days=10, hours=2),
            location="سالن",
            capacity=2,
        )
        services.register_for_event(self.other_student, self.other_event)

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(reverse("events:my_events"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)

    def test_non_student_cannot_access_my_events(self):
        organizer = make_organizer("organizer2")
        self.client.login(username="organizer2", password="StrongPass123!")
        self.assertEqual(self.client.get(reverse("events:my_events")).status_code, 403)

    def test_student_sees_only_own_registrations(self):
        self.client.login(username="student", password="StrongPass123!")
        response = self.client.get(reverse("events:my_events"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "رویداد تأییدشده")
        self.assertContains(response, "رویداد انتظار")
        self.assertContains(response, "رویداد لغو شده")
        self.assertNotContains(response, "رویداد دیگران")

    def test_waitlist_position_is_displayed(self):
        self.client.login(username="student", password="StrongPass123!")
        response = self.client.get(reverse("events:my_events"))
        self.assertEqual(response.status_code, 200)
        waitlisted_items = [
            item for item in response.context["items"]
            if item["registration"].status == Registration.Status.WAITLISTED
        ]
        self.assertEqual(len(waitlisted_items), 1)
        self.assertEqual(waitlisted_items[0]["waiting_position"], 1)

    def test_cancelled_event_is_displayed_with_cancelled_status(self):
        self.client.login(username="student", password="StrongPass123!")
        response = self.client.get(reverse("events:my_events"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "رویداد لغو شده")
        self.assertContains(response, "لغو شده")

class JalaliDateSupportTests(TestCase):
    def test_jalali_to_gregorian_date_conversion(self):
        self.assertEqual(to_jalali("1403-01-01", jalali=True).togregorian(), date(2024, 3, 20))

    def test_jalali_to_gregorian_datetime_conversion(self):
        converted = to_jalali_datetime("1403-01-01 12:30:00", jalali=True).togregorian()
        self.assertEqual(converted.replace(tzinfo=None), datetime(2024, 3, 20, 12, 30, 0))

    def test_persian_and_arabic_digits_are_normalized(self):
        self.assertEqual(normalize_digits("۱۴۰۳-۰۱-۰۱"), "1403-01-01")
        self.assertEqual(normalize_digits("١٤٠٣-٠١-٠١"), "1403-01-01")

    def test_event_form_accepts_jalali_input_and_cleans_to_gregorian(self):
        payload = event_payload(as_form=True)
        form = EventForm(data=payload)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertIsInstance(form.cleaned_data["start_at"], datetime)
        self.assertIsNotNone(form.cleaned_data["start_at"].tzinfo)

    def test_event_form_rejects_invalid_jalali_date(self):
        payload = event_payload(as_form=True)
        payload["start_at_0"] = "1403-13-01"
        form = EventForm(data=payload)
        self.assertFalse(form.is_valid())
        self.assertIn("start_at", form.errors)
        self.assertIn("تاریخ واردشده معتبر نیست", str(form.errors["start_at"]))

    def test_event_form_uses_jalali_date_and_html_time_inputs(self):
        html = str(EventForm()["start_at"])
        self.assertEqual(html.count('type="time"'), 1)
        self.assertEqual(html.count('data-jalali-datepicker="true"'), 1)

    def test_event_form_time_input_uses_ascii_value_on_edit(self):
        organizer = make_organizer("time_organizer")
        start_at = timezone.make_aware(datetime(2030, 5, 10, 9, 45))
        event = services.create_event(
            organizer,
            title="رویداد ساعت",
            description="توضیحات",
            category=Event.Category.SEMINAR,
            start_at=start_at,
            end_at=start_at + timedelta(hours=2),
            location="سالن",
            capacity=5,
        )
        html = str(EventForm(instance=event)["start_at"])
        self.assertIn('type="time"', html)
        self.assertIn('value="09:45"', html)

    def test_organizer_can_create_and_edit_event_with_time_input(self):
        organizer = make_organizer("time_organizer_create")
        self.client.login(username="time_organizer_create", password="StrongPass123!")
        start = timezone.localtime(timezone.now() + timedelta(days=10))
        payload = event_payload(as_form=True, title="رویداد با ساعت")
        payload["start_at_0"] = to_jalali(start).strftime("%Y-%m-%d")
        payload["start_at_1"] = "14:35"
        payload["end_at_0"] = to_jalali(start + timedelta(hours=2)).strftime("%Y-%m-%d")
        payload["end_at_1"] = "16:35"

        response = self.client.post(reverse("events:create_event"), payload)
        self.assertRedirects(response, reverse("events:dashboard"))
        event = Event.objects.get(title="رویداد با ساعت")
        local_start = timezone.localtime(event.start_at)
        local_end = timezone.localtime(event.end_at)
        self.assertEqual((local_start.hour, local_start.minute), (14, 35))
        self.assertEqual((local_end.hour, local_end.minute), (16, 35))

        payload["start_at_1"] = "08:15"
        payload["end_at_1"] = "10:15"
        response = self.client.post(reverse("events:edit_event", args=[event.pk]), payload)
        self.assertRedirects(response, reverse("events:dashboard"))
        event.refresh_from_db()
        local_start = timezone.localtime(event.start_at)
        local_end = timezone.localtime(event.end_at)
        self.assertEqual((local_start.hour, local_start.minute), (8, 15))
        self.assertEqual((local_end.hour, local_end.minute), (10, 15))

    def test_admin_event_form_uses_jalali_split_field(self):
        request = RequestFactory().get("/admin/")
        admin = EventAdmin(Event, AdminSite())
        form_class = admin.get_form(request)
        form = form_class()
        self.assertIsInstance(form.fields["start_at"], SplitJalaliDateTimeField)

    def test_public_detail_displays_jalali_date(self):
        organizer = make_organizer("jalali_organizer")
        fixed_start = timezone.make_aware(datetime(2030, 3, 20, 12, 0, 0))
        event = services.create_event(
            organizer,
            title="رویداد جلالی",
            description="توضیحات",
            category=Event.Category.SEMINAR,
            start_at=fixed_start,
            end_at=fixed_start + timedelta(hours=2),
            location="سالن",
            capacity=5,
        )
        expected = format_jalali(fixed_start)
        response = self.client.get(reverse("events:event_detail", args=[event.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, expected)


class EventScheduleValidationTests(TestCase):
    def setUp(self):
        self.organizer = make_organizer("schedule_organizer")
        self.tehran = ZoneInfo("Asia/Tehran")
        self.now = datetime(2026, 12, 16, 12, 30, tzinfo=self.tehran)

    def _create(self, start_at, end_at, now=None):
        return services.create_event(
            self.organizer,
            title="رویداد زمان‌بندی",
            description="توضیحات",
            category=Event.Category.SEMINAR,
            start_at=start_at,
            end_at=end_at,
            location="سالن",
            capacity=5,
            now=now or self.now,
        )

    def test_rejects_start_on_yesterday(self):
        start = self.now - timedelta(days=1)
        with self.assertRaises(ValidationError) as ctx:
            self._create(start, start + timedelta(hours=2))
        self.assertEqual(ctx.exception.message_dict["start_at"], [services.PAST_START])

    def test_rejects_today_with_past_hour(self):
        start = self.now.replace(hour=11, minute=0)
        with self.assertRaises(ValidationError) as ctx:
            self._create(start, start + timedelta(hours=2))
        self.assertEqual(ctx.exception.message_dict["start_at"], [services.PAST_START])

    def test_accepts_today_with_future_hour(self):
        start = self.now.replace(hour=14, minute=0)
        event = self._create(start, start + timedelta(hours=2))
        self.assertEqual(event.start_at, start)

    def test_accepts_future_date(self):
        start = self.now + timedelta(days=3)
        event = self._create(start, start + timedelta(hours=2))
        self.assertEqual(event.start_at, start)

    def test_rejects_end_before_start(self):
        start = self.now + timedelta(days=1)
        with self.assertRaises(ValidationError) as ctx:
            self._create(start, start - timedelta(minutes=1))
        self.assertEqual(ctx.exception.message_dict["end_at"], [services.END_BEFORE_START])

    def test_edit_rejects_past_start(self):
        start = self.now + timedelta(days=2)
        event = self._create(start, start + timedelta(hours=2))
        past_start = self.now - timedelta(days=1)
        with self.assertRaises(ValidationError) as ctx:
            services.update_event(
                self.organizer,
                event,
                start_at=past_start,
                end_at=past_start + timedelta(hours=2),
                now=self.now,
            )
        self.assertEqual(ctx.exception.message_dict["start_at"], [services.PAST_START])
        event.refresh_from_db()
        self.assertEqual(event.start_at, start)

    def test_edit_rejects_end_before_start(self):
        start = self.now + timedelta(days=2)
        event = self._create(start, start + timedelta(hours=2))
        with self.assertRaises(ValidationError) as ctx:
            services.update_event(
                self.organizer,
                event,
                end_at=start - timedelta(minutes=1),
                now=self.now,
            )
        self.assertEqual(ctx.exception.message_dict["end_at"], [services.END_BEFORE_START])

    def test_started_event_cannot_change_schedule(self):
        start = self.now + timedelta(days=1)
        event = self._create(start, start + timedelta(hours=2))
        after_start = start + timedelta(minutes=30)
        new_start = after_start + timedelta(days=1)
        with self.assertRaises(ValidationError) as ctx:
            services.update_event(
                self.organizer,
                event,
                start_at=new_start,
                end_at=new_start + timedelta(hours=2),
                now=after_start,
            )
        self.assertEqual(ctx.exception.message_dict["start_at"], [services.EVENT_STARTED])
        event.refresh_from_db()
        self.assertEqual(event.start_at, start)

    def test_started_event_allows_non_schedule_edit(self):
        start = self.now + timedelta(days=1)
        event = self._create(start, start + timedelta(hours=2))
        updated = services.update_event(
            self.organizer,
            event,
            title="عنوان تازه",
            start_at=event.start_at,
            end_at=event.end_at,
            now=start + timedelta(minutes=30),
        )
        self.assertEqual(updated.title, "عنوان تازه")

    def test_iran_timezone_midnight_rule(self):
        # 20:00 UTC is 23:30 on the same day in Tehran.
        utc_now = datetime(2026, 12, 16, 20, 0, tzinfo=ZoneInfo("UTC"))
        same_day_late = datetime(2026, 12, 16, 23, 45, tzinfo=self.tehran)
        next_day_early = datetime(2026, 12, 17, 0, 15, tzinfo=self.tehran)
        same_day_past = datetime(2026, 12, 16, 23, 0, tzinfo=self.tehran)
        self.assertEqual(
            timezone.localtime(utc_now, self.tehran).time().isoformat(), "23:30:00"
        )
        self._create(same_day_late, same_day_late + timedelta(hours=1), now=utc_now)
        self._create(next_day_early, next_day_early + timedelta(hours=1), now=utc_now)
        with self.assertRaises(ValidationError) as ctx:
            self._create(same_day_past, same_day_past + timedelta(hours=1), now=utc_now)
        self.assertEqual(ctx.exception.message_dict["start_at"], [services.PAST_START])

    def test_form_shows_past_error_next_to_start_field(self):
        self.client.login(username="schedule_organizer", password="StrongPass123!")
        yesterday = timezone.localtime(
            timezone.now() - timedelta(days=1), self.tehran
        )
        payload = event_payload(as_form=True)
        payload["start_at_0"] = to_jalali(yesterday).strftime("%Y-%m-%d")
        payload["end_at_0"] = to_jalali(yesterday + timedelta(hours=2)).strftime("%Y-%m-%d")
        response = self.client.post(reverse("events:create_event"), payload)
        self.assertEqual(response.status_code, 200)
        self.assertIn("start_at", response.context["form"].errors)
        self.assertContains(response, services.PAST_START)
        self.assertFalse(Event.objects.filter(title=payload["title"]).exists())

    def test_edit_view_shows_past_error_next_to_start_field(self):
        self.client.login(username="schedule_organizer", password="StrongPass123!")
        future_start = timezone.now() + timedelta(days=3)
        event = self._create(future_start, future_start + timedelta(hours=2))
        yesterday = timezone.localtime(timezone.now() - timedelta(days=1), self.tehran)
        payload = event_payload(as_form=True)
        payload["start_at_0"] = to_jalali(yesterday).strftime("%Y-%m-%d")
        payload["end_at_0"] = to_jalali(yesterday + timedelta(hours=2)).strftime("%Y-%m-%d")
        response = self.client.post(
            reverse("events:edit_event", args=[event.pk]), payload
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("start_at", response.context["form"].errors)
        self.assertContains(response, services.PAST_START)
        event.refresh_from_db()
        self.assertEqual(event.start_at, future_start)
