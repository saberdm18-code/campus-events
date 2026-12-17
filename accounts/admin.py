"""Django Admin configuration for accounts."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from accounts.models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (
        ("نقش", {"fields": ("role",)}),
    )
    list_display = ("username", "email", "role", "is_staff", "is_active")
    list_filter = ("role", "is_staff", "is_active", "is_superuser")
    search_fields = ("username", "email")
    list_editable = ("role",)
    actions = ("give_organizer_role",)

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