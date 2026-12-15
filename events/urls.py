"""URL routes for event management."""

from django.urls import path

from events.views import (
    cancel_event,
    create_event,
    dashboard,
    edit_event,
    participants,
)

app_name = "events"

urlpatterns = [
    path("organizer/dashboard/", dashboard, name="dashboard"),
    path("organizer/events/create/", create_event, name="create_event"),
    path("organizer/events/<int:pk>/edit/", edit_event, name="edit_event"),
    path("organizer/events/<int:pk>/cancel/", cancel_event, name="cancel_event"),
    path("organizer/events/<int:pk>/participants/", participants, name="participants"),
]