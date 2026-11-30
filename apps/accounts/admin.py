"""Django admin configuration for accounts."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import StaffProfile, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Admin layout for the email-based User model."""

    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "is_active", "must_change_password"]
    search_fields = ["email", "first_name", "last_name"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "phone")}),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff", "is_superuser", "must_change_password", "groups")},
        ),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "first_name", "last_name", "password1", "password2"),
            },
        ),
    )


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    """Admin layout for StaffProfile."""

    list_display = ["employee_code", "user", "designation", "joined_on"]
    search_fields = ["employee_code", "user__email", "user__first_name", "user__last_name"]
