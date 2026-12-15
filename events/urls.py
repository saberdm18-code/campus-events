"""URL routes for event management."""

from django.urls import path

from events.views import (
    cancel_event,
    cancel_registration,
    create_event,
    dashboard,
    edit_event,
    event_detail,
    event_list,
    my_events,
    participants,
    register_event,
)

app_name = "events"

urlpatterns = [
    path("my-events/", my_events, name="my_events"),
    path("events/", event_list, name="event_list"),
    path("events/<int:pk>/", event_detail, name="event_detail"),
    path("events/<int:pk>/register/", register_event, name="register_event"),
    path("events/<int:pk>/cancel/", cancel_registration, name="cancel_registration"),
    path("organizer/dashboard/", dashboard, name="dashboard"),
    path("organizer/events/create/", create_event, name="create_event"),
    path("organizer/events/<int:pk>/edit/", edit_event, name="edit_event"),
    path("organizer/events/<int:pk>/cancel/", cancel_event, name="cancel_event"),
    path("organizer/events/<int:pk>/participants/", participants, name="participants"),
]