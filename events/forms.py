"""Forms for organizer event management."""

from django import forms

from events.models import Event
from jalali_suite.forms import SplitJalaliDateTimeField

INVALID_JALALI_DATE = (
    "تاریخ واردشده معتبر نیست. تاریخ را به شکل سال-ماه-روز وارد کنید؛ مثال: ۱۴۰۵-۰۱-۰۱"
)


class PersianSplitJalaliDateTimeField(SplitJalaliDateTimeField):
    """Split Jalali date/time field with a Persian error message for the date."""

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