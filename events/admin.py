"""Django Admin configuration for events."""

from django.contrib import admin

from events.models import Event, Registration


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "organizer",
        "status",
        "start_at",
        "capacity",
        "confirmed_count",
    )
    list_filter = ("status", "category")
    search_fields = ("title", "location", "organizer__username")
    readonly_fields = ("confirmed_count",)


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ("event", "student", "status", "created_at", "cancelled_at")
    list_filter = ("status",)
    search_fields = ("event__title", "student__username")
    readonly_fields = ("created_at", "cancelled_at")