"""Forms for organizer event management."""

import datetime

from django import forms

from events.models import Event
from jalali_suite.forms import SplitJalaliDateTimeField
from jalali_suite.widgets import JalaliSplitDateTimeWidget, JalaliTimeWidget

INVALID_JALALI_DATE = (
    "تاریخ واردشده معتبر نیست. تاریخ را به شکل سال-ماه-روز وارد کنید؛ مثال: ۱۴۰۵-۰۱-۰۱"
)


class NativeTimeInput(JalaliTimeWidget):
    """HTML time input that keeps ASCII digits for the native time picker."""

    input_type = "time"

    def build_attrs(self, base_attrs, extra_attrs=None):
        attrs = super().build_attrs(base_attrs, extra_attrs)
        attrs.pop("data-digits", None)
        return attrs

    def format_value(self, value):
        if value in (None, ""):
            return None
        if isinstance(value, (datetime.time, datetime.datetime)):
            return value.strftime("%H:%M")
        return value


class JalaliDateNativeTimeWidget(JalaliSplitDateTimeWidget):
    """Keep the Jalali date picker and use a native time input."""

    time_widget_class = NativeTimeInput


class PersianSplitJalaliDateTimeField(SplitJalaliDateTimeField):
    """Split Jalali date/time field with a Persian error message for the date."""

    widget = JalaliDateNativeTimeWidget

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.fields[0].error_messages["invalid"] = INVALID_JALALI_DATE


class EventForm(forms.ModelForm):
    """Collect event data. Business rules stay in the service layer."""

    start_at = PersianSplitJalaliDateTimeField(label="زمان شروع")
    end_at = PersianSplitJalaliDateTimeField(label="زمان پایان")

    class Meta:
        model = Event
        fields = [
            "title",
            "description",
            "category",
            "start_at",
            "end_at",
            "location",
            "capacity",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
        }