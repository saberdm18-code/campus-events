"""Views for organizer event management."""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from events import services
from events.forms import EventForm


def organizer_required(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_organizer:
            return HttpResponseForbidden()
        return view(request, *args, **kwargs)

    return wrapped


@organizer_required
def dashboard(request):
    events = services.organizer_events(request.user)
    return render(request, "events/dashboard.html", {"events": events})


@organizer_required
def create_event(request):
    if request.method == "POST":
        form = EventForm(request.POST)
        if form.is_valid():
            try:
                services.create_event(request.user, **form.cleaned_data)
            except ValidationError as exc:
                for message in exc.messages:
                    form.add_error(None, message)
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
                for message in exc.messages:
                    form.add_error(None, message)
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


@organizer_required
def participants(request, pk):
    try:
        event = services.organizer_event(request.user, pk)
    except services.Event.DoesNotExist:
        raise Http404
    except ValidationError:
        return HttpResponseForbidden()

    registrations = services.event_participants(request.user, event)
    return render(
        request,
        "events/participants.html",
        {"event": event, "registrations": registrations},
    )