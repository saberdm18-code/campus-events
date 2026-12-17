"""Views for event management."""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from events import services
from events.forms import EventForm
from events.models import Event, Registration


def organizer_required(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_organizer:
            return HttpResponseForbidden()
        return view(request, *args, **kwargs)

    return wrapped


def student_required(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_student:
            return HttpResponseForbidden()
        return view(request, *args, **kwargs)

    return wrapped


@organizer_required
def dashboard(request):
    events = list(services.organizer_events(request.user))
    now = timezone.now()
    for event in events:
        event.remaining = max(event.capacity - event.confirmed_count, 0)
        event.is_started = now >= event.start_at
    return render(
        request,
        "events/dashboard.html",
        {
            "events": events,
            "published_count": sum(
                1 for event in events if event.status == Event.Status.PUBLISHED
            ),
            "cancelled_count": sum(
                1 for event in events if event.status == Event.Status.CANCELLED
            ),
            "confirmed_total": sum(event.confirmed_count for event in events),
            "waitlisted_total": sum(event.waitlisted_count for event in events),
        },
    )


def _add_service_errors(form, exc):
    """Put domain errors next to their form field (or on the form)."""
    if not hasattr(exc, "message_dict"):
        for message in exc.messages:
            form.add_error(None, message)
        return
    for field, messages in exc.message_dict.items():
        target = field if field in form.fields else None
        for message in messages:
            form.add_error(target, message)


@organizer_required
def create_event(request):
    if request.method == "POST":
        form = EventForm(request.POST)
        if form.is_valid():
            try:
                services.create_event(request.user, **form.cleaned_data)
            except ValidationError as exc:
                _add_service_errors(form, exc)
            else:
                messages.success(request, "رویداد با موفقیت ایجاد شد.")
                return redirect("events:dashboard")
    else:
        form = EventForm()

    return render(
        request,
        "events/event_form.html",
        {"form": form, "page_title": "ایجاد رویداد"},
    )


@organizer_required
def edit_event(request, pk):
    try:
        event = services.organizer_event(request.user, pk)
    except services.Event.DoesNotExist:
        raise Http404
    except ValidationError:
        return HttpResponseForbidden()

    if request.method == "POST":
        form = EventForm(request.POST, instance=event)
        if form.is_valid():
            try:
                services.update_event(request.user, event, **form.cleaned_data)
            except ValidationError as exc:
                _add_service_errors(form, exc)
            else:
                messages.success(request, "رویداد با موفقیت ویرایش شد.")
                return redirect("events:dashboard")
    else:
        form = EventForm(instance=event)

    return render(
        request,
        "events/event_form.html",
        {"form": form, "page_title": "ویرایش رویداد", "event": event},
    )


@organizer_required
@require_POST
def cancel_event(request, pk):
    try:
        event = services.organizer_event(request.user, pk)
    except services.Event.DoesNotExist:
        raise Http404
    except ValidationError:
        return HttpResponseForbidden()

    try:
        services.cancel_event(request.user, event)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "رویداد با موفقیت لغو شد.")

    return redirect("events:dashboard")


def home(request):
    events = list(services.public_events()[:3])
    return render(
        request,
        "home.html",
        {"events": events, "categories": Event.Category.choices},
    )


def event_list(request):
    search = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    events = services.public_events(search=search, category=category)
    return render(
        request,
        "events/event_list.html",
        {
            "events": events,
            "search": search,
            "category": category,
            "categories": Event.Category.choices,
        },
    )


def event_detail(request, pk):
    try:
        event = services.public_event(pk)
    except Event.DoesNotExist:
        raise Http404

    seat_state = services.event_seat_state(
        event,
        request.user if request.user.is_authenticated else None,
    )
    return render(
        request,
        "events/event_detail.html",
        {"event": event, "seat_state": seat_state},
    )


@student_required
@require_POST
def register_event(request, pk):
    try:
        event = services.public_event(pk)
    except Event.DoesNotExist:
        raise Http404

    try:
        services.register_for_event(request.user, event)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "ثبت‌نام با موفقیت انجام شد.")

    return redirect("events:event_detail", pk=pk)


@student_required
@require_POST
def cancel_registration(request, pk):
    try:
        event = services.public_event(pk)
    except Event.DoesNotExist:
        raise Http404

    try:
        services.cancel_registration(request.user, event)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "ثبت‌نام با موفقیت لغو شد.")

    return redirect("events:event_detail", pk=pk)


@student_required
def my_events(request):
    registrations = services.student_events(request.user)
    items = []
    for registration in registrations:
        waiting_position = None
        if registration.status == Registration.Status.WAITLISTED:
            waiting_position = services.event_seat_state(
                registration.event, request.user
            ).waiting_position
        items.append(
            {"registration": registration, "waiting_position": waiting_position}
        )
    return render(
        request,
        "events/my_events.html",
        {
            "items": items,
            "confirmed_count": sum(
                1
                for item in items
                if item["registration"].status == Registration.Status.CONFIRMED
            ),
            "waitlisted_count": sum(
                1
                for item in items
                if item["registration"].status == Registration.Status.WAITLISTED
            ),
        },
    )


@organizer_required
def participants(request, pk):
    try:
        event = services.organizer_event(request.user, pk)
    except services.Event.DoesNotExist:
        raise Http404
    except ValidationError:
        return HttpResponseForbidden()

    registrations = services.event_participants(request.user, event)
    confirmed_registrations = []
    waitlisted_registrations = []
    cancelled_registrations = []
    for registration in registrations:
        if registration.status == Registration.Status.CONFIRMED:
            confirmed_registrations.append(registration)
        elif registration.status == Registration.Status.WAITLISTED:
            waitlisted_registrations.append(
                {
                    "registration": registration,
                    "position": len(waitlisted_registrations) + 1,
                }
            )
        else:
            cancelled_registrations.append(registration)
    return render(
        request,
        "events/participants.html",
        {
            "event": event,
            "registrations": registrations,
            "confirmed_registrations": confirmed_registrations,
            "waitlisted_registrations": waitlisted_registrations,
            "cancelled_registrations": cancelled_registrations,
        },
    )