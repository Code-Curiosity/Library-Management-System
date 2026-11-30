"""Admin configuration for core settings."""

from django.contrib import admin

from .models import Setting


@admin.register(Setting)
class SettingAdmin(admin.ModelAdmin):
    """Admin layout for library-wide settings."""

    list_display = ["key", "value", "value_type", "updated_by", "updated_at"]
    search_fields = ["key", "description"]
