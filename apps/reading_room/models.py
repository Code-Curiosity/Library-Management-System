"""Models for the reading_room app: ReadingSession and ReadingSessionCopy."""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.inventory.models import BookCopy


class ReadingSession(models.Model):
    """A reading-room visit (free for Members, paid Day/Hourly pass for walk-ins)."""

    class PassType(models.TextChoices):
        MEMBER_FREE = "MEMBER_FREE", "Member (Free)"
        DAY = "DAY", "Day Pass"
        HOURLY = "HOURLY", "Hourly Pass"

    member = models.ForeignKey(
        "members.Member",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reading_sessions",
    )
    visitor_name = models.CharField(max_length=200, blank=True)
    visitor_phone = models.CharField(max_length=20, blank=True)
    visitor_id_type = models.CharField(max_length=30, blank=True)
    visitor_id_number = models.CharField(
        max_length=50,
        blank=True,
        help_text="Stores only the last 4 digits (masked) for privacy.",
    )
    seat_no = models.CharField(max_length=10, blank=True)
    check_in = models.DateTimeField()
    check_out = models.DateTimeField(null=True, blank=True)
    checked_in_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reading_check_ins",
    )
    pass_type = models.CharField(
        max_length=12,
        choices=PassType.choices,
        default=PassType.DAY,
    )
    fee_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    payment = models.ForeignKey(
        "payments.Payment",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reading_sessions",
    )
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-check_in"]
        permissions = [
            ("manage_reading_room", "Can check readers in/out and log reference copies"),
        ]

    def __str__(self):
        who = self.member.full_name if self.member else self.visitor_name
        return f"Session #{self.pk}: {who} ({self.pass_type})"


class ReadingSessionCopy(models.Model):
    """Reference or in-library books used during a ReadingSession."""

    session = models.ForeignKey(
        ReadingSession,
        on_delete=models.PROTECT,
        related_name="copies_used",
    )
    copy = models.ForeignKey(
        "inventory.BookCopy",
        on_delete=models.PROTECT,
        related_name="reading_usages",
    )
    taken_at = models.DateTimeField(auto_now_add=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    condition_at_take = models.CharField(
        max_length=10,
        choices=BookCopy.Condition.choices,
        default=BookCopy.Condition.GOOD,
    )
    condition_at_return = models.CharField(
        max_length=10,
        choices=BookCopy.Condition.choices,
        blank=True,
    )
    return_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-taken_at"]
        verbose_name_plural = "Reading session copies"
        constraints = [
            models.UniqueConstraint(
                fields=["copy"],
                condition=Q(returned_at__isnull=True),
                name="unique_open_reading_session_copy",
            ),
        ]

    def __str__(self):
        return f"{self.copy.barcode} in Session #{self.session_id}"
