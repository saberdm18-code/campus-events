"""Django Admin configuration for events."""

from django.contrib import admin
from django.utils.html import format_html

from jalali_suite.admin import JalaliDateModelAdmin
from jalali_suite.forms import SplitJalaliDateTimeField
from jalali_suite.utils import format_jalali

from events.forms import INVALID_JALALI_DATE
from events.models import Event, Registration


@admin.register(Event)
class EventAdmin(JalaliDateModelAdmin):
    jalali_widgets_for_gregorian_fields = True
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

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if isinstance(field, SplitJalaliDateTimeField):
            field.fields[0].error_messages["invalid"] = INVALID_JALALI_DATE
        return field


@admin.register(Registration)
class RegistrationAdmin(JalaliDateModelAdmin):
    jalali_widgets_for_gregorian_fields = True
    list_display = ("event", "student", "status", "created_at", "cancelled_at")
    list_filter = ("status",)
    search_fields = ("event__title", "student__username")
    readonly_fields = ("created_at", "cancelled_at")

    def _jalali_column(self, field):
        """Show a dash instead of the English word None for an empty date."""
        @admin.display(description=field.verbose_name, ordering=field.name)
        def column(obj):
            value = getattr(obj, field.name)
            if value is None:
                return "-"
            return format_html("<bdi>{}</bdi>", format_jalali(value))

        column.__name__ = f"jalali_{field.name}"
        return column
