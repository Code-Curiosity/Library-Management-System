"""Models for the core app: editable library-wide Setting table."""

from django.conf import settings
from django.db import models


class Setting(models.Model):
    """Key-value configuration table editable by Admin in the UI."""

    class ValueType(models.TextChoices):
        INT = "INT", "Integer"
        DECIMAL = "DECIMAL", "Decimal"
        STR = "STR", "Text"
        BOOL = "BOOL", "Boolean"

    key = models.CharField(max_length=100, unique=True)
    value = models.TextField(blank=True)
    value_type = models.CharField(
        max_length=10,
        choices=ValueType.choices,
        default=ValueType.STR,
    )
    description = models.CharField(max_length=255, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="updated_settings",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["key"]
        permissions = [
            ("manage_settings", "Can view and edit library-wide settings"),
        ]

    def __str__(self):
        return f"{self.key} = {self.value}"
