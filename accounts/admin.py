"""Django Admin configuration for accounts."""

from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import AdminPasswordChangeForm
from django.contrib.auth.models import Group, Permission
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from accounts.models import User

PERSIAN_PASSWORD_CHANGE_HELP = mark_safe(
    "مشخص می‌کند که کاربر بتواند با گذرواژه احراز هویت کند یا نه. در صورت "
    "غیرفعال بودن، ممکن است همچنان بتواند از روش‌های احراز هویت دیگر مانند "
    "ورود یکپارچه یا سامانه‌های سازمانی استفاده کند."
    '<ul id="id_unusable_warning" class="messagelist"><li class="warning">'
    "در صورت غیرفعال بودن، گذرواژهٔ کنونی این کاربر از بین خواهد رفت."
    "</li></ul>"
)


class PersianAdminPasswordChangeForm(AdminPasswordChangeForm):
    """Admin password form with a fully Persian warning help text."""

    usable_password_help_text = PERSIAN_PASSWORD_CHANGE_HELP

PERMISSION_ACTION_LABELS = (
    ("Can add ", "افزودن"),
    ("Can change ", "تغییر"),
    ("Can delete ", "حذف"),
    ("Can view ", "مشاهده"),
)

PERMISSION_MODEL_LABELS = {
    "log entry": "گزارش رویداد",
    "permission": "اجازه",
    "group": "گروه",
    "content type": "نوع محتوا",
    "session": "نشست",
}


def translate_permission_name(name: str) -> str:
    """Translate the built-in English permission verb and model name."""
    for source, target in PERMISSION_ACTION_LABELS:
        if name.startswith(source):
            model_name = name[len(source):]
            return f"{target} {PERMISSION_MODEL_LABELS.get(model_name, model_name)}"
    return name


def permission_label(permission: Permission) -> str:
    """Return a Persian label for a permission selector option."""
    return (
        f"{permission.content_type.app_labeled_name} | "
        f"{translate_permission_name(permission.name)}"
    )


def boolean_icon(value: bool):
    """Show the standard admin boolean icon with a Persian alt label."""
    icon = "admin/img/icon-yes.svg" if value else "admin/img/icon-no.svg"
    label = "بله" if value else "خیر"
    return format_html('<img src="{}" alt="{}">', static(icon), label)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (
        ("نقش", {"fields": ("role",)}),
    )
    list_display = (
        "username",
        "email",
        "role",
        "staff_status",
        "active_status",
    )
    list_filter = ("role", "is_staff", "is_active", "is_superuser")
    search_fields = ("username", "email")
    list_editable = ("role",)
    actions = ("give_organizer_role",)
    change_password_form = PersianAdminPasswordChangeForm

    @admin.display(
        description=User._meta.get_field("is_staff").verbose_name,
        ordering="is_staff",
    )
    def staff_status(self, obj):
        return boolean_icon(obj.is_staff)

    @admin.display(
        description=User._meta.get_field("is_active").verbose_name,
        ordering="is_active",
    )
    def active_status(self, obj):
        return boolean_icon(obj.is_active)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        field = super().formfield_for_manytomany(db_field, request, **kwargs)
        if db_field.name == "user_permissions":
            field.label_from_instance = permission_label
        return field

    @admin.action(description="اعطای نقش برگزارکننده")
    def give_organizer_role(self, request, queryset):
        for user in queryset:
            if user.pk != request.user.pk:
                user.set_role(User.Role.ORGANIZER)

    def save_model(self, request, obj, form, change):
        # An admin must not remove their own panel access by changing
        # their role from the admin screens.
        if change and obj.pk == request.user.pk and "role" in form.changed_data:
            obj.role = request.user.role
        super().save_model(request, obj, form, change)


admin.site.unregister(Group)


@admin.register(Group)
class GroupAdmin(BaseGroupAdmin):
    def formfield_for_manytomany(self, db_field, request=None, **kwargs):
        field = super().formfield_for_manytomany(db_field, request=request, **kwargs)
        if db_field.name == "permissions":
            field.label_from_instance = permission_label
        return field
