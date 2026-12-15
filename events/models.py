"""Event and registration data models.

Only data, fields and database constraints live here. Business rules R1-R7
belong to `events/services.py`.
"""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q


class Event(models.Model):
    class Category(models.TextChoices):
        WORKSHOP = "workshop", "کارگاه"
        SEMINAR = "seminar", "سخنرانی"
        COMPETITION = "competition", "مسابقه"
        TRIP = "trip", "بازدید"
        OTHER = "other", "سایر"

    class Status(models.TextChoices):
        PUBLISHED = "published", "منتشرشده"
        CANCELLED = "cancelled", "لغوشده"

    title = models.CharField("عنوان", max_length=200)
    description = models.TextField("توضیحات", blank=True)
    category = models.CharField(
        "دسته‌بندی",
        max_length=20,
        choices=Category.choices,
        default=Category.OTHER,
    )
    start_at = models.DateTimeField("زمان شروع")
    end_at = models.DateTimeField("زمان پایان")
    location = models.CharField("مکان", max_length=200)
    capacity = models.PositiveIntegerField(
        "ظرفیت",
        validators=[MinValueValidator(1)],
    )
    confirmed_count = models.PositiveIntegerField(
        "تعداد تأییدشده",
        default=0,
        editable=False,
        help_text="فقط لایهٔ سرویس این مقدار را تغییر می‌دهد.",
    )
    status = models.CharField(
        "وضعیت",
        max_length=20,
        choices=Status.choices,
        default=Status.PUBLISHED,
    )
    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="organized_events",
        verbose_name="برگزارکننده",
        limit_choices_to={"role": "organizer"},
    )

    class Meta:
        verbose_name = "رویداد"
        verbose_name_plural = "رویدادها"
        ordering = ["start_at", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_at__gt=F("start_at")),
                name="event_end_after_start",
            ),
            models.CheckConstraint(
                condition=Q(category__in=["workshop", "seminar", "competition", "trip", "other"]),
                name="event_category_valid",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["published", "cancelled"]),
                name="event_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(capacity__gte=1),
                name="event_capacity_at_least_one",
            ),
            models.CheckConstraint(
                condition=Q(confirmed_count__gte=0),
                name="event_confirmed_count_not_negative",
            ),
        ]

    def __str__(self) -> str:
        return self.title


class Registration(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "تأییدشده"
        WAITLISTED = "waitlisted", "لیست انتظار"
        CANCELLED = "cancelled", "لغوشده"

    ACTIVE_STATUSES = (Status.CONFIRMED, Status.WAITLISTED)

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="registrations",
        verbose_name="رویداد",
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="registrations",
        verbose_name="دانشجو",
    )
    status = models.CharField(
        "وضعیت",
        max_length=20,
        choices=Status.choices,
        default=Status.CONFIRMED,
    )
    created_at = models.DateTimeField("زمان ثبت‌نام", auto_now_add=True)
    cancelled_at = models.DateTimeField("زمان لغو", null=True, blank=True)

    class Meta:
        verbose_name = "ثبت‌نام"
        verbose_name_plural = "ثبت‌نام‌ها"
        ordering = ["created_at", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["event", "student"],
                condition=Q(status__in=["confirmed", "waitlisted"]),
                name="unique_active_registration",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["confirmed", "waitlisted", "cancelled"]),
                name="registration_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(cancelled_at__isnull=True) | Q(status="cancelled"),
                name="registration_cancelled_at_only_when_cancelled",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.student} - {self.event} ({self.get_status_display()})"
