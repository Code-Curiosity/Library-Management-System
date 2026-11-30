"""Models for the reservations app: Reservation (title hold queue)."""

from django.db import models
from django.db.models import Q


class Reservation(models.Model):
    """First-come queue entry for a Book title when no copy is available."""

    class Status(models.TextChoices):
        WAITING = "WAITING", "Waiting"
        READY = "READY", "Ready for pickup"
        FULFILLED = "FULFILLED", "Fulfilled"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"

    book = models.ForeignKey(
        "catalog.Book",
        on_delete=models.PROTECT,
        related_name="reservations",
    )
    member = models.ForeignKey(
        "members.Member",
        on_delete=models.PROTECT,
        related_name="reservations",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.WAITING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    ready_at = models.DateTimeField(null=True, blank=True)
    ready_until = models.DateField(null=True, blank=True)
    copy = models.ForeignKey(
        "inventory.BookCopy",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reservations",
    )

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["book", "member"],
                condition=Q(status__in=["WAITING", "READY"]),
                name="unique_active_reservation_per_member_book",
            ),
        ]
        permissions = [
            ("manage_reservations", "Can place and cancel holds on behalf of members"),
        ]

    def __str__(self):
        return f"Hold #{self.pk}: {self.member.member_no} → {self.book.title} ({self.status})"
