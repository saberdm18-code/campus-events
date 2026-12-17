"""Business rules R1-R7 for events and registrations.

This is the only layer that decides capacity, the waiting list, promotion,
duplicates and past events. Views read the request, call one of these
functions and show the result or the error. Templates only display what
this module prepares.

Concurrency: SQLite has no row locks, so each decision uses one conditional
UPDATE inside a transaction (see docs/ARCHITECTURE.md, section 7).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q, QuerySet, Value
from django.db.models.functions import Greatest
from django.utils import timezone

from accounts.models import User
from events.models import Event, Registration

# Persian messages. Forms show them and views can redirect safely.
DUPLICATE_REGISTRATION = "شما در این رویداد ثبت‌نام فعال دارید."
EVENT_CANCELLED = "این رویداد لغو شده است."
EVENT_STARTED = "زمان برگزاری رویداد فرا رسیده است."
NOT_OWNER = "شما برگزارکنندهٔ این رویداد نیستید."
NO_ACTIVE_REGISTRATION = "ثبت‌نام فعالی برای لغو وجود ندارد."
CAPACITY_TOO_SMALL = "ظرفیت نمی‌تواند کمتر از تعداد ثبت‌نام‌های تأییدشده باشد."
CAPACITY_BELOW_ONE = "ظرفیت باید حداقل ۱ نفر باشد."
END_BEFORE_START = "زمان پایان باید بعد از زمان شروع باشد."
ALREADY_CANCELLED = "این رویداد قبلاً لغو شده است."
NOT_STUDENT = "فقط دانشجو می‌تواند در رویداد ثبت‌نام کند."
STATE_CHANGED = "وضعیت ثبت‌نام تغییر کرده است. دوباره تلاش کنید."
EVENT_STATE_CHANGED = "شمارش ثبت‌نام‌های رویداد ناهماهنگ است. دوباره تلاش کنید."
PAST_START = (
    "زمان شروع رویداد گذشته است؛ لطفاً تاریخ و ساعت معتبر و آینده‌ای انتخاب کنید."
)

IRAN_TIME_ZONE = ZoneInfo("Asia/Tehran")


def _iran_now(now: datetime | None = None) -> datetime:
    """Current time in Iran. Uses the server clock, not an external web service."""
    return timezone.localtime(now or timezone.now(), IRAN_TIME_ZONE)


def _check_future_start(start_at: datetime, now: datetime) -> None:
    if start_at <= now:
        raise ValidationError({"start_at": PAST_START})


def _check_end_after_start(start_at: datetime, end_at: datetime) -> None:
    if end_at <= start_at:
        raise ValidationError({"end_at": END_BEFORE_START})


def _check_capacity(capacity: int) -> None:
    if capacity < 1:
        raise ValidationError(CAPACITY_BELOW_ONE)


def _check_owner(organizer: User, event: Event) -> None:
    if event.organizer_id != organizer.pk:
        raise ValidationError(NOT_OWNER)


def _check_open_for_registration(event: Event, now: datetime) -> None:
    if event.status == Event.Status.CANCELLED:
        raise ValidationError(EVENT_CANCELLED)
    if now >= event.start_at:
        raise ValidationError(EVENT_STARTED)


# --- Rules R1, R2, R4, R5: registering -------------------------------------


@transaction.atomic
def register_for_event(
    student: User,
    event: Event,
    *,
    now: datetime | None = None,
) -> Registration:
    """Register a student for an event.

    Rules: R1 (capacity), R2 (waiting list), R4 (one active row per
    student and event), R5 (not after start).

    The seat is taken with one conditional UPDATE on the event row. If the
    update hits zero rows, the event is full and the student joins the end
    of the waiting list. A second active row is stopped by the partial
    unique constraint, even if two requests pass the check at the same time.
    """
    now = now or timezone.now()
    if student.role != User.Role.STUDENT:
        raise ValidationError(NOT_STUDENT)
    event = Event.objects.get(pk=event.pk)
    _check_open_for_registration(event, now)

    if _active_registration(event, student) is not None:
        raise ValidationError(DUPLICATE_REGISTRATION)

    took_seat = _take_seat(event.pk, now)

    if not took_seat:
        # Another request may have filled, cancelled or started the event.
        event.refresh_from_db()
        _check_open_for_registration(event, now)
        if event.confirmed_count < event.capacity:
            # A seat opened between the two statements. Try once more.
            took_seat = _take_seat(event.pk, now)
            if not took_seat:
                event.refresh_from_db()
                _check_open_for_registration(event, now)

    status = (
        Registration.Status.CONFIRMED
        if took_seat
        else Registration.Status.WAITLISTED
    )

    try:
        # Savepoint: a failed INSERT must not poison the outer transaction
        # before the raise below rolls the seat back.
        with transaction.atomic():
            return Registration.objects.create(
                event=event,
                student=student,
                status=status,
            )
    except IntegrityError as exc:
        raise ValidationError(DUPLICATE_REGISTRATION) from exc


# --- Rules R3, R5: cancelling a registration -------------------------------


@transaction.atomic
def cancel_registration(
    student: User,
    event: Event,
    *,
    now: datetime | None = None,
) -> Registration:
    """Cancel the student's active registration for an event.

    Rules: R3 (the first waiting person takes the free seat), R5 (not after
    start). The row is kept with status "cancelled" and a time, so history
    stays and the student can register again (R4).

    An event that is already cancelled is not open for changes (R7).
    """
    now = now or timezone.now()
    event = Event.objects.get(pk=event.pk)
    if event.status == Event.Status.CANCELLED:
        raise ValidationError(EVENT_CANCELLED)
    if now >= event.start_at:
        raise ValidationError(EVENT_STARTED)

    registration = _active_registration(event, student)
    if registration is None:
        raise ValidationError(NO_ACTIVE_REGISTRATION)

    was_confirmed = registration.status == Registration.Status.CONFIRMED

    cancelled = (
        Registration.objects.filter(
            pk=registration.pk,
            status=registration.status,
        ).update(
            status=Registration.Status.CANCELLED,
            cancelled_at=now,
        )
        == 1
    )
    if not cancelled:
        raise ValidationError(STATE_CHANGED)

    if was_confirmed:
        freed = (
            Event.objects.filter(pk=event.pk, confirmed_count__gt=0).update(
                confirmed_count=F("confirmed_count") - 1
            )
            == 1
        )
        if not freed:
            # The counter says zero while a confirmed row exists: do not
            # hide it. Raising rolls the whole cancel back.
            raise ValidationError(EVENT_STATE_CHANGED)
        _promote_first_waiting(event)

    registration.refresh_from_db()
    return registration


def _take_seat(event_id: int, now: datetime) -> bool:
    """Take one seat with a single conditional UPDATE (R1).

    Returns True when a seat was taken. Returns False when the event is
    full, cancelled or already started.
    """
    return (
        Event.objects.filter(
            pk=event_id,
            status=Event.Status.PUBLISHED,
            start_at__gt=now,
            confirmed_count__lt=F("capacity"),
        ).update(confirmed_count=F("confirmed_count") + 1)
        == 1
    )


def _promote_first_waiting(event: Event) -> Registration | None:
    """Give the free seat to the first waiting student (R3).

    Waiting order comes from created_at, then pk as a tie-breaker. For each
    candidate, a conditional UPDATE takes a seat only when one is free, so
    the count can never pass capacity, even if the counter was already
    wrong. Then a conditional UPDATE promotes that one row. If the row was
    changed by another request, the seat goes back and the loop tries the
    next waiting student.
    """
    waiting = Registration.objects.filter(
        event=event,
        status=Registration.Status.WAITLISTED,
    ).order_by("created_at", "pk")

    for candidate in waiting:
        took = (
            Event.objects.filter(
                pk=event.pk,
                confirmed_count__lt=F("capacity"),
            ).update(confirmed_count=F("confirmed_count") + 1)
            == 1
        )
        if not took:
            return None
        promoted = (
            Registration.objects.filter(
                pk=candidate.pk,
                status=Registration.Status.WAITLISTED,
            ).update(status=Registration.Status.CONFIRMED)
            == 1
        )
        if promoted:
            candidate.refresh_from_db()
            return candidate
        # Another request changed this row. Give the seat back.
        Event.objects.filter(pk=event.pk, confirmed_count__gt=0).update(
            confirmed_count=F("confirmed_count") - 1
        )
    return None


# --- Organizer actions ------------------------------------------------------


def create_event(
    organizer: User,
    *,
    title: str,
    start_at: datetime,
    end_at: datetime,
    location: str,
    capacity: int,
    category: str = Event.Category.OTHER,
    description: str = "",
    now: datetime | None = None,
) -> Event:
    """Create an event owned by the organizer. Start must be in the future (Iran time)."""
    _check_future_start(start_at, _iran_now(now))
    _check_end_after_start(start_at, end_at)
    _check_capacity(capacity)
    return Event.objects.create(
        organizer=organizer,
        title=title,
        description=description,
        category=category,
        start_at=start_at,
        end_at=end_at,
        location=location,
        capacity=capacity,
    )


@transaction.atomic
def update_event(
    organizer: User,
    event: Event,
    *,
    title: str | None = None,
    description: str | None = None,
    category: str | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    location: str | None = None,
    capacity: int | None = None,
    now: datetime | None = None,
) -> Event:
    """Edit an event. Only the owner may edit it.

    A future event must keep a future start in Iran time and end after start.
    A started event cannot have its schedule changed. Rule R6: the new
    capacity cannot be below the number of confirmed registrations. A field
    passed as None is left as it is.
    """
    event = Event.objects.get(pk=event.pk)
    _check_owner(organizer, event)

    changes: dict[str, object] = {}
    if title is not None:
        changes["title"] = title
    if description is not None:
        changes["description"] = description
    if category is not None:
        changes["category"] = category
    if location is not None:
        changes["location"] = location

    new_start = start_at if start_at is not None else event.start_at
    new_end = end_at if end_at is not None else event.end_at
    schedule_changed = (
        (start_at is not None and start_at != event.start_at)
        or (end_at is not None and end_at != event.end_at)
    )
    if schedule_changed:
        current_time = _iran_now(now)
        if current_time >= event.start_at:
            raise ValidationError({"start_at": EVENT_STARTED})
        _check_future_start(new_start, current_time)
        _check_end_after_start(new_start, new_end)
    if start_at is not None:
        changes["start_at"] = start_at
    if end_at is not None:
        changes["end_at"] = end_at

    if capacity is not None:
        _check_capacity(capacity)

    if capacity is not None:
        # R6 guard inside the write itself: a new registration that takes a
        # seat at the same time makes this UPDATE match zero rows.
        changed = (
            Event.objects.filter(
                pk=event.pk,
                confirmed_count__lte=capacity,
            ).update(capacity=capacity)
            == 1
        )
        if not changed:
            raise ValidationError(CAPACITY_TOO_SMALL)
        event.capacity = capacity

    for field, value in changes.items():
        setattr(event, field, value)
    if changes:
        event.save(update_fields=list(changes))
    return event


@transaction.atomic
def cancel_event(
    organizer: User,
    event: Event,
    *,
    now: datetime | None = None,
) -> Event:
    """Cancel an event (R7). Only the owner may cancel it, and only before
    it starts.

    The event row stays. Its registrations stay too, so students still see
    the event in "My Events" with the cancelled label. A cancelled event
    leaves the public list.
    """
    now = now or timezone.now()
    event = Event.objects.get(pk=event.pk)
    _check_owner(organizer, event)
    if event.status == Event.Status.CANCELLED:
        raise ValidationError(ALREADY_CANCELLED)
    if now >= event.start_at:
        raise ValidationError(EVENT_STARTED)

    cancelled = (
        Event.objects.filter(
            pk=event.pk,
            status=Event.Status.PUBLISHED,
            start_at__gt=now,
        ).update(status=Event.Status.CANCELLED)
        == 1
    )
    if not cancelled:
        # Another request changed the event between the checks and now.
        event.refresh_from_db()
        if event.status == Event.Status.CANCELLED:
            raise ValidationError(ALREADY_CANCELLED)
        raise ValidationError(EVENT_STARTED)

    event.status = Event.Status.CANCELLED
    return event


# --- Queries and display data -----------------------------------------------


def public_events(
    *,
    search: str = "",
    category: str | None = None,
) -> QuerySet[Event]:
    """The public list: published events only, ordered by start time (R7)."""
    queryset = Event.objects.filter(status=Event.Status.PUBLISHED)
    if category and category in Event.Category.values:
        queryset = queryset.filter(category=category)
    search = search.strip()
    if search:
        queryset = queryset.filter(
            Q(title__icontains=search)
            | Q(description__icontains=search)
            | Q(location__icontains=search)
        )
    return queryset.annotate(
        remaining=Greatest(F("capacity") - F("confirmed_count"), Value(0))
    ).order_by("start_at", "pk")


def public_event(event_id: int) -> Event:
    """Return one published event for the public pages."""
    return Event.objects.get(pk=event_id, status=Event.Status.PUBLISHED)


def student_events(student: User) -> QuerySet[Registration]:
    """Rows for "My Events": active registrations plus any row whose event
    was cancelled, so the student sees that event with the cancelled label
    (R7). Rows the student cancelled themselves stay in the database as
    history but are not shown by default.
    """
    return (
        Registration.objects.filter(student=student)
        .filter(Q(status__in=Registration.ACTIVE_STATUSES) | Q(event__status=Event.Status.CANCELLED))
        .select_related("event")
        .order_by("event__start_at", "event__pk", "pk")
    )


def organizer_events(organizer: User) -> QuerySet[Event]:
    """Events owned by the organizer, newest schedule first."""
    return (
        Event.objects.filter(organizer=organizer)
        .annotate(
            waitlisted_count=Count(
                "registrations",
                filter=Q(registrations__status=Registration.Status.WAITLISTED),
            )
        )
        .order_by("start_at", "pk")
    )


def organizer_event(organizer: User, event_id: int) -> Event:
    """Return one event owned by the organizer or raise a domain error."""
    event = Event.objects.get(pk=event_id)
    _check_owner(organizer, event)
    return event


def event_participants(organizer: User, event: Event) -> QuerySet[Registration]:
    """Registrations for an event owned by the organizer."""
    _check_owner(organizer, event)
    return (
        Registration.objects.filter(event=event)
        .select_related("student")
        .order_by("created_at", "pk")
    )


@dataclass(frozen=True)
class SeatState:
    """Everything a template needs to show one event for one student."""

    event: Event
    capacity: int
    confirmed: int
    remaining: int
    is_full: bool
    is_open: bool
    registration_status: str | None
    waiting_position: int | None
    can_register: bool
    can_cancel: bool


def event_seat_state(
    event: Event,
    student: User | None = None,
    *,
    now: datetime | None = None,
) -> SeatState:
    """Return seat count and the student's status, prepared for display.

    Waiting position is 1 for the first waiting student, 2 for the next,
    and so on. It counts active waiting rows in created_at order.
    """
    now = now or timezone.now()
    event = Event.objects.get(pk=event.pk)
    active = _active_registration(event, student) if student is not None else None
    status = active.status if active is not None else None

    waiting_position = None
    if status == Registration.Status.WAITLISTED:
        waiting_ids = list(
            Registration.objects.filter(
                event=event,
                status=Registration.Status.WAITLISTED,
            )
            .order_by("created_at", "pk")
            .values_list("pk", flat=True)
        )
        waiting_position = waiting_ids.index(active.pk) + 1

    remaining = max(event.capacity - event.confirmed_count, 0)
    is_open = event.status == Event.Status.PUBLISHED and now < event.start_at

    return SeatState(
        event=event,
        capacity=event.capacity,
        confirmed=event.confirmed_count,
        remaining=remaining,
        is_full=remaining == 0,
        is_open=is_open,
        registration_status=status,
        waiting_position=waiting_position,
        can_register=is_open and status is None and student is not None,
        can_cancel=is_open and status is not None,
    )


def _active_registration(event: Event, student: User) -> Registration | None:
    return Registration.objects.filter(
        event=event,
        student=student,
        status__in=Registration.ACTIVE_STATUSES,
    ).first()
