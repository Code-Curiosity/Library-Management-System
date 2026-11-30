"""Models for the inventory app: BookCopy and DamageRecord."""

from django.conf import settings
from django.db import models


class BookCopy(models.Model):
    """One physical copy of a Book title, identified by its unique barcode."""

    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        ISSUED = "ISSUED", "Issued"
        RESERVED = "RESERVED", "Reserved"
        LOST = "LOST", "Lost"
        IN_REPAIR = "IN_REPAIR", "In Repair"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    class Condition(models.TextChoices):
        GOOD = "GOOD", "Good"
        FAIR = "FAIR", "Fair"
        DAMAGED = "DAMAGED", "Damaged"
        UNUSABLE = "UNUSABLE", "Unusable"

    book = models.ForeignKey(
        "catalog.Book",
        on_delete=models.PROTECT,
        related_name="copies",
    )
    barcode = models.CharField(max_length=40, unique=True)
    shelf_location = models.CharField(max_length=50, blank=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.AVAILABLE,
    )
    condition = models.CharField(
        max_length=10,
        choices=Condition.choices,
        default=Condition.GOOD,
    )
    condition_notes = models.TextField(blank=True)
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Optional copy-specific price; falls back to Book.price.",
    )
    acquired_on = models.DateField()
    source = models.CharField(max_length=100, blank=True, default="Purchase")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["barcode"]
        verbose_name_plural = "Book copies"
        permissions = [
            ("manage_inventory", "Can add, edit, and update physical copies"),
        ]

    def __str__(self):
        return f"{self.barcode} — {self.book.title}"

    @property
    def effective_price(self):
        """Return copy price if set, otherwise the title's default price."""
        return self.price if self.price is not None else self.book.price


class DamageRecord(models.Model):
    """One damage event found on a copy (at return or later review)."""

    class Severity(models.TextChoices):
        MINOR = "MINOR", "Minor"
        MAJOR = "MAJOR", "Major"
        UNUSABLE = "UNUSABLE", "Unusable"

    copy = models.ForeignKey(
        BookCopy,
        on_delete=models.PROTECT,
        related_name="damage_records",
    )
    loan = models.ForeignKey(
        "circulation.Loan",
        on_delete=models.PROTECT,
        related_name="damage_records",
    )
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reported_damages",
    )
    severity = models.CharField(max_length=10, choices=Severity.choices)
    condition_before = models.CharField(max_length=10, choices=BookCopy.Condition.choices)
    condition_after = models.CharField(max_length=10, choices=BookCopy.Condition.choices)
    description = models.TextField()
    photo = models.ImageField(upload_to="inventory/damage/", blank=True, null=True)
    charge_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Damage on {self.copy.barcode} ({self.severity})"
